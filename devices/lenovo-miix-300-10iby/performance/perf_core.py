"""Read-only Linux metrics and deterministic, bounded policy for TabletOS."""
import os
import pathlib
import re
import time
import json
import socket
import hashlib
import tempfile

PROFILES = ('eco', 'balanced', 'turbo', 'stock')
RUNTIME = pathlib.Path('/run/tabletos-performance')
SOCKET = RUNTIME / 'control.sock'
STATE = RUNTIME / 'state.json'
MIB = 1024 * 1024


def read(path, default=''):
    try:
        return pathlib.Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return default


def number(path):
    try:
        return int(read(path))
    except ValueError:
        return None


def psi(path):
    result = {}
    for line in read(path).splitlines():
        m = re.match(r'(some|full)\s+avg10=(\d+(?:\.\d+)?)\b', line)
        if m:
            result[m[1]] = float(m[2])
    return result


def memory(path='/proc/meminfo'):
    result = {}
    for line in read(path).splitlines():
        m = re.match(r'(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)\s+kB', line)
        if m:
            result[m[1]] = int(m[2]) * 1024
    return result


def swap_info(proc='/proc/swaps', sysroot='/sys'):
    paths = [line.split()[0] for line in read(proc).splitlines()[1:] if line.split()]
    result = {'active': bool(paths), 'zram_only': bool(paths) and all(re.fullmatch(r'/dev/zram\d+', p) for p in paths),
              'logical': 0, 'physical': 0, 'capacity': 0, 'devices': 0}
    for p in paths:
        if not re.fullmatch(r'/dev/zram\d+', p):
            continue
        d = pathlib.Path(sysroot) / 'block' / pathlib.Path(p).name
        try:
            mm = [int(x) for x in read(d / 'mm_stat').split()]
            capacity = number(d / 'disksize')
            if len(mm) < 3 or capacity is None:
                continue
            result['logical'] += mm[0]; result['physical'] += mm[2]
            result['capacity'] += capacity; result['devices'] += 1
        except ValueError:
            continue
    return result


def root_sd(mountinfo='/proc/self/mountinfo', sysroot='/sys'):
    """Only a physical MMC SD card containing the mounted /; never eMMC or other disks."""
    for line in read(mountinfo).splitlines():
        fields = line.split()
        if len(fields) < 7 or fields[4] != '/' or not re.fullmatch(r'\d+:\d+', fields[2]):
            continue
        try:
            dev = (pathlib.Path(sysroot) / 'dev/block' / fields[2]).resolve(strict=True)
        except OSError:
            return None
        if (dev / 'partition').exists():
            dev = dev.parent
        if re.fullmatch(r'mmcblk\d+', dev.name) and read(dev / 'device/type') == 'SD' and (dev / 'queue').is_dir():
            return dev
        return None
    return None


def cpu_ticks(path='/proc/stat'):
    try:
        a = [int(x) for x in read(path).splitlines()[0].split()[1:9]]
        return (sum(a), a[3] + a[4]) if len(a) >= 5 else None
    except (ValueError, IndexError):
        return None


def cpu_busy(old, new):
    if old is None or new is None or new[0] <= old[0]:
        return None
    return round(max(0, min(100, 100 * (1 - (new[1] - old[1]) / (new[0] - old[0])))), 1)


def cpu_temperature(sysroot='/sys'):
    vals = []
    for d in pathlib.Path(sysroot).glob('class/thermal/thermal_zone*'):
        kind = read(d / 'type').lower()
        if kind in ('x86_pkg_temp', 'cpu_thermal', 'cpu-thermal') or kind.startswith(('soc_dts', 'coretemp')):
            vals.append(number(d / 'temp'))
    for d in pathlib.Path(sysroot).glob('class/hwmon/hwmon*'):
        if read(d / 'name') == 'coretemp':
            vals.extend(number(p) for p in d.glob('temp*_input'))
    valid = [v / 1000 for v in vals if v is not None and 0 < v <= 125000]
    return max(valid) if valid else None


def power(sysroot='/sys'):
    batteries, mains = [], []
    for d in pathlib.Path(sysroot).glob('class/power_supply/*'):
        kind = read(d / 'type')
        if kind == 'Battery' and read(d / 'present') != '0':
            v = number(d / 'capacity')
            if v is not None and 0 <= v <= 100:
                batteries.append(v)
        elif kind in ('Mains', 'USB', 'USB_C', 'USB_PD'):
            n = number(d / 'online')
            if n in (0, 1):
                mains.append(bool(n))
    return min(batteries) if batteries else None, any(mains) if mains else None


def policies(sysroot='/sys'):
    return sorted(pathlib.Path(sysroot).glob('devices/system/cpu/cpufreq/policy*'))


def governor(available, mode):
    choices = {'eco': ('powersave', 'schedutil', 'ondemand'),
               'balanced': ('schedutil', 'ondemand', 'powersave'),
               'turbo': ('performance', 'schedutil', 'ondemand', 'powersave')}
    return next((g for g in choices.get(mode, ()) if g in available), None)


def selected_scheduler(value):
    m = re.search(r'\[([a-z0-9_-]+)\]', value)
    return m[1] if m else None


class Policy:
    """Hysteresis: no boost with missing sensors, no killing apps or overclocking."""
    def __init__(self):
        self.hot = False; self.low = False; self.pressure = False; self.boost = False

    def decide(self, requested, cpu, temp, battery, ac, available_mib, memory_psi, zram_only):
        if temp is not None:
            self.hot = temp >= (68 if self.hot else 78)
        if battery is not None:
            self.low = battery <= (20 if self.low else 12)
        # An unknown thermal sensor never permits turbo.
        boost_safe = temp is not None and temp < 75 and not self.hot and not self.low and (ac is True or (battery is not None and battery >= 25))
        if not boost_safe:
            self.boost = False
        elif ac is True and cpu is not None:
            self.boost = cpu >= (45 if self.boost else 80)
        else:
            self.boost = False
        if available_mib is not None or memory_psi is not None:
            if self.pressure:
                self.pressure = (available_mib is not None and available_mib < 300) or (memory_psi is not None and memory_psi >= 3)
            else:
                self.pressure = (available_mib is not None and available_mib < 180) or (memory_psi is not None and memory_psi >= 10)
        if requested == 'stock':
            return {'effective': 'stock', 'reason': 'Original kernel settings', 'swappiness': None, 'pressure': self.pressure}
        effective = requested
        reason = 'Selected profile'
        if self.hot or self.low:
            effective, reason = 'eco', 'Thermal or low battery limit'
        elif requested == 'turbo' and not boost_safe:
            effective, reason = 'balanced', 'Turbo requires known safe temperature and power'
        elif requested == 'balanced' and self.boost:
            effective, reason = 'turbo', 'Adaptive boost on AC'
        return {'effective': effective, 'reason': reason, 'swappiness': (145 if self.pressure else 110) if zram_only else None, 'pressure': self.pressure}


def state_read():
    try:
        s = json.loads(STATE.read_text())
        if not isinstance(s, dict) or time.monotonic() - s.get('monotonic', -1e9) > 25:
            return None
        return s
    except (OSError, ValueError, TypeError):
        return None


def set_profile(profile):
    if profile not in PROFILES:
        raise ValueError('Invalid profile')
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
        s.settimeout(4)
        s.connect(str(SOCKET)); s.sendall(profile.encode('ascii'))
        response = s.recv(256).decode('utf-8', 'replace')
    if response != 'OK':
        raise RuntimeError(response or 'No response from service')


def benchmark(directory, size=8 * MIB, repeats=32):
    """Explicit, small user-space benchmark; no raw devices, no cache dropping."""
    import shutil
    directory = pathlib.Path(directory)
    if not directory.is_dir() or shutil.disk_usage(directory).free < size * 4:
        raise RuntimeError('Insufficient free space in benchmark directory')
    buf = bytes((i % 251 for i in range(4096))) * (size // 4096)
    t = time.perf_counter()
    for _ in range(repeats):
        hashlib.sha256(buf).digest()
    cpu = size * repeats / MIB / max(time.perf_counter() - t, 1e-6)
    t = time.perf_counter()
    copy = bytearray(len(buf))
    for _ in range(repeats):
        copy[:] = buf
    mem = size * repeats / MIB / max(time.perf_counter() - t, 1e-6)
    del copy
    with tempfile.TemporaryFile(dir=directory) as f:
        t = time.perf_counter(); f.write(buf); f.flush(); os.fsync(f.fileno())
        write = size / MIB / max(time.perf_counter() - t, 1e-6)
        f.seek(0); t = time.perf_counter(); data = f.read(size)
        cached = len(data) / MIB / max(time.perf_counter() - t, 1e-6)
        if data != buf:
            raise RuntimeError('Benchmark readback mismatch')
    return {'sha256_mib_s': round(cpu, 1), 'copy_mib_s': round(mem, 1), 'fsync_write_mib_s': round(write, 1), 'cached_read_mib_s': round(cached, 1)}
