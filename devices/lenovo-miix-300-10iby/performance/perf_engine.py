#!/usr/bin/python3
"""Root service: allowlisted profile commands; restores settings on clean stop."""
import argparse
import grp
import json
import os
import pathlib
import pwd
import signal
import socket
import struct
import time
import sys
from perf_core import *

PROFILE_FILE = pathlib.Path('/var/lib/tabletos-performance/profile')


class Tunables:
    def __init__(self):
        self.original = {}; self.errors = set()

    def apply(self, path, value, original=None):
        path = pathlib.Path(path)
        current = read(path)
        if not current or value is None:
            return
        value = str(value)
        if original is None:
            original = current
        if current == value or selected_scheduler(current) == value:
            return
        try:
            path.write_text(value + '\n')
            self.original.setdefault(path, original)
        except OSError as exc:
            self.errors.add(f'{path.name}: {exc.strerror or exc}')

    def restore(self, paths=None):
        for p in reversed(list(self.original)):
            if paths is not None and p not in paths:
                continue
            try:
                p.write_text(self.original[p] + '\n')
                del self.original[p]
            except OSError as exc:
                self.errors.add(f'restore {p.name}: {exc.strerror or exc}')


def atomic_text(path, value, mode=0o644):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        os.fchmod(f.fileno(), mode); f.write(value)
    os.replace(tmp, path)


def peer_allowed(conn, uid):
    _pid, peer_uid, _gid = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))
    return peer_uid in (0, uid)


def requested_profile():
    value = read(PROFILE_FILE)
    return value if value in PROFILES else 'balanced'


def run():
    if os.geteuid() != 0:
        raise RuntimeError('Root service only')
    # The unit creates both root-owned directories. A non-tablet user cannot replace them.
    if read('/usr/share/tabletos/image-version') != '0.6.5':
        raise RuntimeError('This service is restricted to the v0.6.5 performance image')
    uid = pwd.getpwnam('tablet').pw_uid
    gid = grp.getgrnam('tablet').gr_gid
    profile = requested_profile()
    policy = Policy(); knobs = Tunables(); old = None; sd = root_sd(); initial_sd = False
    vm = pathlib.Path('/proc/sys/vm')
    stopping = False
    def stop(_sig, _frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    SOCKET.unlink(missing_ok=True)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(str(SOCKET)); os.chown(SOCKET, 0, gid); os.chmod(SOCKET, 0o660)
            server.listen(4)
            deadline = 0
            while not stopping:
                now = time.monotonic()
                if now >= deadline:
                    tick = cpu_ticks(); cpu = cpu_busy(old, tick); old = tick
                    mem = memory(); swap = swap_info(); mp = psi('/proc/pressure/memory'); ip = psi('/proc/pressure/io')
                    battery, ac = power(); temp = cpu_temperature(); available = mem.get('MemAvailable')
                    decision = policy.decide(profile, cpu, temp, battery, ac, available / MIB if available is not None else None, mp.get('some'), swap['zram_only'])
                    if profile == 'stock':
                        knobs.restore(); initial_sd = False
                    else:
                        if swap['zram_only']:
                            knobs.apply(vm / 'swappiness', decision['swappiness']); knobs.apply(vm / 'page-cluster', 0)
                        else:
                            knobs.restore({vm / 'swappiness', vm / 'page-cluster'})
                        # Only existing CPU policies, no max/min frequency or voltage writes.
                        for d in policies():
                            knobs.apply(d / 'scaling_governor', governor(read(d / 'scaling_available_governors').split(), decision['effective']))
                        # Set once, only while I/O pressure is low. Never tune eMMC.
                        if sd and not initial_sd and ip.get('some', 100) < 5:
                            queue = sd / 'queue'; sched = queue / 'scheduler'; before = read(sched)
                            candidates = before.replace('[', '').replace(']', '').split()
                            choice = next((x for x in ('bfq', 'mq-deadline') if x in candidates), None)
                            if selected_scheduler(before) and choice:
                                knobs.apply(sched, choice, selected_scheduler(before))
                            knobs.apply(queue / 'read_ahead_kb', 128)
                            # Only ratio -> bytes conversion with reversible paired values.
                            # Retain whichever representation was active originally.
                            for kind, size in (('dirty_background', 8*MIB), ('dirty', 32*MIB)):
                                byte_path = vm / (kind + '_bytes'); ratio_path = vm / (kind + '_ratio')
                                prev_bytes = number(byte_path); prev_ratio = number(ratio_path)
                                if prev_bytes is not None and prev_ratio is not None:
                                    if prev_bytes == 0 and prev_ratio > 0:
                                        knobs.apply(byte_path, size)
                                        if byte_path in knobs.original:
                                            # Restore the original ratio (writing it disables bytes).
                                            del knobs.original[byte_path]; knobs.original[ratio_path] = str(prev_ratio)
                                    else:
                                        knobs.apply(byte_path, size)
                            initial_sd = True
                    governors = sorted(set(filter(None, (read(d/'scaling_governor') for d in policies()))))
                    freqs = [number(d/'scaling_cur_freq') for d in policies()]; freqs = [v for v in freqs if v is not None]
                    gpu = []
                    for d in pathlib.Path('/sys/class/drm').glob('card[0-9]*/device'):
                        try:
                            driver = (d/'driver').resolve(strict=True).name
                        except OSError:
                            continue
                        gpu.append({'driver': driver, 'busy': number(d/'gpu_busy_percent')})
                    result = dict(decision, requested=profile, cpu=cpu, cpu_mhz=round(sum(freqs)/len(freqs)/1000) if freqs else None,
                                  governors=governors, mem=mem, zram=swap, temperature=temp, battery=battery, ac=ac,
                                  memory_psi=mp, io_psi=ip, cpu_psi=psi('/proc/pressure/cpu'), gpu=gpu,
                                  sd=sd.name if sd else None, scheduler=selected_scheduler(read(sd/'queue/scheduler')) if sd else None,
                                  mglru=read('/sys/kernel/mm/lru_gen/enabled') or None, swappiness_actual=number(vm/'swappiness'),
                                  kernel=os.uname().release, errors=sorted(knobs.errors)[:20], monotonic=now, version='0.6.5')
                    atomic_text(STATE, json.dumps(result, sort_keys=True) + '\n')
                    deadline = now + 5
                server.settimeout(min(0.5, max(0.01, deadline - time.monotonic())))
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    try:
                        conn.settimeout(0.3)
                        if not peer_allowed(conn, uid):
                            conn.sendall(b'ERROR: unauthorized local user'); continue
                        raw = conn.recv(32)
                        if raw not in tuple(p.encode('ascii') for p in PROFILES):
                            conn.sendall(b'ERROR: invalid profile'); continue
                        new = raw.decode('ascii')
                        if new != profile:
                            atomic_text(PROFILE_FILE, new + '\n', 0o644); profile = new
                        deadline = 0
                        conn.sendall(b'OK')
                    except OSError:
                        continue
    finally:
        knobs.restore(); SOCKET.unlink(missing_ok=True); STATE.unlink(missing_ok=True)


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        print(json.dumps(Policy().decide('turbo', 90, None, 90, True, 500, 0, True)))
    else:
        run()
