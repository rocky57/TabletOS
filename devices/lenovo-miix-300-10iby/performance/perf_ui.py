#!/usr/bin/python3
"""Lightweight GTK3 touch dashboard. All probing and benchmarks run unprivileged."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
from perf_core import *
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib, Gio


def display_probe():
    def command(args, env=None):
        if shutil.which(args[0]) is None:
            return 127, args[0] + ' not installed'
        try:
            p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', env=env, timeout=7)
            return p.returncode, p.stdout[:50000]
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 1, str(exc)
    code, egl = command(['eglinfo', '-B'])
    # Prefer the actual Wayland platform; do not infer the compositor renderer
    # from a working X11, GBM or software-only EGL platform.
    sections = re.split(r'(?m)^\s*(\w+(?: \w+)?) platform:\s*$', egl)
    wl = next((sections[i+1] for i in range(1, len(sections)-1, 2) if sections[i].lower() == 'wayland'), '')
    driver = re.search(r'(?im)^\s*EGL driver name:\s*(\S+)', wl)
    name = driver.group(1) if driver else None
    if name and name.lower() in ('swrast', 'llvmpipe', 'softpipe', 'kms_swrast'):
        rendering = 'Software EGL: ' + name
    elif name:
        rendering = 'Wayland EGL driver: ' + name
    else:
        rendering = 'Wayland EGL renderer: unknown (see report)'
    va_reports = []
    h264 = False
    for node in sorted(pathlib.Path('/dev/dri').glob('renderD*'))[:2]:
        rc, va = command(['vainfo', '--display', 'drm', '--device', str(node)])
        va_reports.append(str(node) + '\n' + va)
        if rc == 0 and re.search(r'VAProfileH264\w*\s*:\s*VAEntrypointVLD\b', va):
            h264 = True; break
    return rendering, ('H.264 VA-API decode supported' if h264 else 'H.264 VA-API not verified'), egl + '\n\n' + '\n\n'.join(va_reports)


def fmt(value, suffix='', decimals=0):
    return 'N/A' if value is None else f'{value:.{decimals}f}{suffix}'


def save_benchmark(result, profile):
    path = pathlib.Path(os.environ.get('XDG_STATE_HOME', str(pathlib.Path.home()/'.local/state'))) / 'tabletos-performance'
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    previous = None
    f = path/'last-benchmark.json'
    try:
        previous = json.loads(f.read_text())
    except (OSError, ValueError):
        pass
    # Do not let a user-owned symlink redirect the temporary write.
    fd, temp = tempfile.mkstemp(prefix='benchmark-', dir=path)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump({'kernel': os.uname().release, 'profile': profile, 'result': result, 'time': time.time()}, stream)
        os.replace(temp, f)
    finally:
        pathlib.Path(temp).unlink(missing_ok=True)
    return previous


class Dashboard:
    def __init__(self):
        self.window = Gtk.Window(title='TabletOS Performance Center')
        self.window.set_default_size(420, 470)
        self.window.connect('destroy', Gtk.main_quit)
        header = Gtk.HeaderBar(title='Performance Center', show_close_button=True)
        header.set_subtitle('Miix Performance 0.6.4')
        self.window.set_titlebar(header)
        scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.window.add(scroll)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        scroll.add(body)
        self.status = Gtk.Label(xalign=0, wrap=True); body.pack_start(self.status, False, False, 0)
        self.profile_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5, homogeneous=True)
        self.buttons = {}; self.syncing = False; self.working = False
        for profile in PROFILES:
            b = Gtk.ToggleButton(label=profile.title()); b.set_size_request(-1, 44)
            b.connect('clicked', self.change, profile)
            self.buttons[profile] = b; self.profile_box.pack_start(b, True, True, 0)
        body.pack_start(self.profile_box, False, False, 0)
        self.reason = Gtk.Label(xalign=0, wrap=True); body.pack_start(self.reason, False, False, 0)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        body.pack_start(grid, False, False, 0)
        self.metrics = {}
        for i, key in enumerate(('CPU', 'RAM', 'ZRAM', 'Temperature', 'Battery', 'GPU', 'Memory PSI', 'I/O PSI')):
            f = Gtk.Frame(label=key)
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=6, margin_bottom=8, margin_start=8, margin_end=8)
            f.add(col); value = Gtk.Label(xalign=0, wrap=True); bar = Gtk.ProgressBar()
            col.pack_start(value, False, False, 0); col.pack_start(bar, False, False, 0)
            self.metrics[key] = (value, bar); grid.attach(f, i%2, i//2, 1, 1)
        schemas = Gio.SettingsSchemaSource.get_default()
        schema = schemas.lookup('org.gnome.desktop.interface', True) if schemas else None
        if schema and schema.has_key('enable-animations'):
            self.settings = Gio.Settings.new('org.gnome.desktop.interface')
            anim = Gtk.CheckButton(label='Enable desktop animations'); anim.set_size_request(-1, 44)
            anim.set_active(self.settings.get_boolean('enable-animations'))
            anim.set_sensitive(self.settings.is_writable('enable-animations'))
            anim.connect('toggled', lambda b: self.settings.set_boolean('enable-animations', b.get_active()))
            body.pack_start(anim, False, False, 0)
        self.details = Gtk.Label(xalign=0, wrap=True, selectable=True); body.pack_start(self.details, False, False, 0)
        self.gpu = Gtk.Label(xalign=0, wrap=True, selectable=True); self.gpu.set_text('GPU / video: not tested yet'); body.pack_start(self.gpu, False, False, 0)
        self.probe_btn = Gtk.Button(label='Check GPU / video acceleration'); self.probe_btn.set_size_request(-1, 44)
        self.probe_btn.connect('clicked', self.probe); body.pack_start(self.probe_btn, False, False, 0)
        self.bench_btn = Gtk.Button(label='Run benchmark (8 MiB disk write)'); self.bench_btn.set_size_request(-1, 44)
        self.bench_btn.connect('clicked', self.bench); body.pack_start(self.bench_btn, False, False, 0)
        self.benchmark_text = Gtk.Label(xalign=0, wrap=True, selectable=True); body.pack_start(self.benchmark_text, False, False, 0)
        self.info = Gtk.Label(label='Stock restores runtime kernel settings (not desktop defaults). Turbo is capped by temperature and battery. PSI is time stalled, not RAM usage.', xalign=0, wrap=True)
        body.pack_start(self.info, False, False, 0)
        self.window.show_all(); self.refresh(); GLib.timeout_add_seconds(2, self.refresh)

    def metric(self, key, value, fraction=None):
        label, bar = self.metrics[key]; label.set_text(value)
        bar.set_visible(fraction is not None)
        if fraction is not None:
            bar.set_fraction(max(0.0, min(1.0, fraction)))

    def refresh(self):
        s = state_read(); live = s is not None
        self.syncing = True
        try:
            for k, b in self.buttons.items():
                b.set_sensitive(live and not self.working)
                b.set_active(live and s.get('requested') == k)
        finally:
            self.syncing = False
        if not live:
            self.status.set_text('Performance service unavailable or data stale.'); self.reason.set_text('Run: systemctl status tabletos-performance.service')
            for key in self.metrics:
                self.metric(key, 'N/A')
            self.details.set_text(''); return True
        self.status.set_text(f"Kernel: {s.get('kernel', 'N/A')}")
        self.reason.set_text(f"Effective: {s.get('effective','N/A').title()} — {s.get('reason','')}")
        cpu, mhz = s.get('cpu'), s.get('cpu_mhz')
        self.metric('CPU', fmt(cpu, '%') + ' / ' + fmt(mhz, ' MHz'), cpu/100 if cpu is not None else None)
        mem = s.get('mem', {}); total = mem.get('MemTotal'); available = mem.get('MemAvailable')
        used = total - available if total is not None and available is not None else None
        self.metric('RAM', f'{fmt(used/MIB if used is not None else None, " MiB")} / {fmt(total/MIB if total else None, " MiB")}', used/total if used is not None and total else None)
        z = s.get('zram', {}); cap = z.get('capacity', 0); logical = z.get('logical', 0); physical = z.get('physical', 0)
        self.metric('ZRAM', f'{logical/MIB:.0f} MiB in / {physical/MIB:.0f} MiB RAM' if cap else 'Inactive / unknown', logical/cap if cap else None)
        temp, battery = s.get('temperature'), s.get('battery')
        self.metric('Temperature', fmt(temp, ' °C', 1))
        self.metric('Battery', fmt(battery, '%') + (' · AC' if s.get('ac') is True else ''), battery/100 if battery is not None else None)
        gpu = s.get('gpu', []); busy = next((g['busy'] for g in gpu if g.get('driver')=='i915' and g.get('busy') is not None), None)
        self.metric('GPU', ', '.join(sorted({g['driver'] for g in gpu})) or 'N/A', busy/100 if busy is not None else None)
        for key, name in (('Memory PSI', 'memory_psi'), ('I/O PSI', 'io_psi')):
            v = s.get(name, {}).get('some'); self.metric(key, fmt(v, '% stalled', 1), v/100 if v is not None else None)
        details = 'CPU governor: ' + (', '.join(s.get('governors', [])) or 'N/A')
        details += f"\nRoot SD: {s.get('sd') or 'not detected'} / {s.get('scheduler') or 'N/A'}"
        details += f"\nMGLRU: {s.get('mglru') or 'N/A'} | swappiness: {s.get('swappiness_actual')}"
        if s.get('errors'):
            details += '\nTuning warnings: ' + '; '.join(s['errors'])
        self.details.set_text(details); return True

    def change(self, _button, profile):
        if self.syncing or self.working:
            return
        self.working = True
        for b in self.buttons.values(): b.set_sensitive(False)
        def work():
            try:
                set_profile(profile); message = 'Profile requested: ' + profile.title()
            except (OSError, RuntimeError, ValueError) as exc:
                message = 'Cannot switch profile: ' + str(exc)
            GLib.idle_add(done, message)
        def done(message):
            self.working = False; self.refresh(); self.benchmark_text.set_text(message); return False
        threading.Thread(target=work, daemon=True).start()

    def probe(self, _button):
        self.probe_btn.set_sensitive(False); self.gpu.set_text('Checking actual Wayland EGL and VA-API…')
        def work():
            try:
                render, video, report = display_probe()
                text = render + '\n' + video
                path = pathlib.Path(os.environ.get('XDG_STATE_HOME', str(pathlib.Path.home()/'.local/state'))) / 'tabletos-performance'
                path.mkdir(parents=True, exist_ok=True, mode=0o700)
                fd, file = tempfile.mkstemp(prefix='gpu-report-', dir=path)
                with os.fdopen(fd, 'w') as f: f.write(report)
                os.replace(file, path/'gpu-report.txt')
                text += '\nReport: ' + str(path/'gpu-report.txt')
            except Exception as exc:
                text = 'Probe failed: ' + str(exc)
            GLib.idle_add(done, text)
        def done(text):
            self.gpu.set_text(text); self.probe_btn.set_sensitive(True); return False
        threading.Thread(target=work, daemon=True).start()

    def bench(self, _button):
        s = state_read() or {}; mem = memory(); available = mem.get('MemAvailable')
        if available is None or available < 256*MIB or s.get('pressure') or (s.get('temperature') or 0) >= 75:
            self.benchmark_text.set_text('Benchmark skipped: memory pressure, high temperature, or unavailable memory data.'); return
        profile = s.get('requested', 'unknown') + '/' + s.get('effective', 'unknown')
        self.bench_btn.set_sensitive(False); self.profile_box.set_sensitive(False)
        self.benchmark_text.set_text('Running small CPU, memory and file benchmark…')
        def work():
            try:
                result = benchmark(pathlib.Path.home()); prev = save_benchmark(result, profile)
                names = {'sha256_mib_s':'CPU SHA256', 'copy_mib_s':'Memory copy', 'fsync_write_mib_s':'File write + fsync', 'cached_read_mib_s':'Cached read'}
                lines = [profile]
                for k,v in result.items():
                    line = f'{names[k]}: {v:.1f} MiB/s'
                    if isinstance(prev, dict) and isinstance(prev.get('result'), dict):
                        p = prev['result'].get(k)
                        if isinstance(p, (int,float)) and p > 0:
                            line += f' ({(v/p-1)*100:+.0f}% vs last)'
                    lines.append(line)
                if prev:
                    lines.append('Previous: ' + str(prev.get('profile','unknown')) + ' / ' + str(prev.get('kernel','unknown')))
                lines.append('Cached reads are not SD throughput. Compare repeated runs under the same conditions.')
                text = '\n'.join(lines)
            except Exception as exc:
                text = 'Benchmark failed: ' + str(exc)
            GLib.idle_add(done, text)
        def done(text):
            self.benchmark_text.set_text(text); self.bench_btn.set_sensitive(True); self.profile_box.set_sensitive(True); return False
        threading.Thread(target=work, daemon=True).start()


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        print('PASS: GTK3 dashboard imported')
    else:
        app = Dashboard()
        if '--smoke-test' in sys.argv:
            GLib.timeout_add(300, lambda: (Gtk.main_quit(), False)[1])
        else:
            GLib.timeout_add_seconds(1, lambda: (app.probe(app.probe_btn), False)[1])
        Gtk.main()
