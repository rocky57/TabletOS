#!/usr/bin/python3
"""Optional bounded GTK GLArea probe in an isolated child process.
Measures actual context renderer and frame callbacks, not game or desktop FPS.
"""
import ctypes as C
import ctypes.util
import json
import statistics
import time
import sys


def main():
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk, Gdk, GLib
    if not Gtk.init_check()[0]: raise RuntimeError('No accessible GTK display')
    lib=C.CDLL(ctypes.util.find_library('GL') or 'libGL.so.1')
    lib.glGetString.argtypes=[C.c_uint];lib.glGetString.restype=C.c_char_p
    lib.glClearColor.argtypes=[C.c_float]*4;lib.glClear.argtypes=[C.c_uint]
    lib.glReadPixels.argtypes=[C.c_int,C.c_int,C.c_int,C.c_int,C.c_uint,C.c_uint,C.c_void_p]
    lib.glGetError.restype=C.c_uint
    lib.glDisable.argtypes=[C.c_uint]
    window=Gtk.Window(title='TabletOS - krótki test grafiki')
    window.set_default_size(360,220);window.set_resizable(False)
    box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5)
    box.pack_start(Gtk.Label(label='Test GL / renderowanie przez 3 sekundy'),False,False,4)
    area=Gtk.GLArea();area.set_required_version(3,2);area.set_auto_render(False);box.pack_start(area,True,True,0);window.add(box)
    start=time.monotonic(); ticks=[]; result={}; errors=[]; done=[False]
    def finish():
        if done[0]:return False
        done[0]=True
        intervals=[(b-a)*1000 for a,b in zip(ticks,ticks[1:])]
        result.update(frames=len(ticks), elapsed_s=round(time.monotonic()-start,3),
                      p95_ms=round(sorted(intervals)[min(len(intervals)-1,int(.95*len(intervals)))],2) if intervals else None,
                      median_ms=round(statistics.median(intervals),2) if intervals else None,
                      max_ms=round(max(intervals),2) if intervals else None, errors=errors,
                      backend=Gdk.Display.get_default().__gtype__.name)
        print('TABLETOS_GL_RESULT '+json.dumps(result),flush=True);Gtk.main_quit();return False
    def render(widget, _context):
        try:
            if widget.get_error(): raise RuntimeError(str(widget.get_error()))
            if not ticks:
                for key,enum in [('vendor',0x1F00),('renderer',0x1F01),('version',0x1F02)]:
                    result[key]=(lib.glGetString(enum) or b'').decode('utf-8','replace')
                # Verify a real color draw and readback, not just a renderer string.
                lib.glDisable(0x8DB9)  # GL_FRAMEBUFFER_SRGB (desktop GL)
                lib.glClearColor(.25,.5,.75,1.);lib.glClear(0x4000)
                pixel=(C.c_ubyte*4)();lib.glReadPixels(0,0,1,1,0x1908,0x1401,pixel)
                result['readback_ok']=all(abs(a-b)<=5 for a,b in zip(pixel[:3],(64,128,191))) and lib.glGetError()==0
            else:
                lib.glClearColor(.12,.25+.12*(len(ticks)%2),.48,1);lib.glClear(0x4000)
            ticks.append(time.monotonic())
            if ticks[-1]-start>=3: GLib.idle_add(finish)
        except Exception as exc:
            errors.append(str(exc));GLib.idle_add(finish)
        return True
    def tick(*_):
        if done[0]: return False
        if area.get_error(): errors.append(str(area.get_error()));GLib.idle_add(finish);return False
        area.queue_render();return True
    area.connect('render',render);window.connect('destroy',lambda *_:finish())
    window.show_all();area.add_tick_callback(tick);GLib.timeout_add_seconds(5,finish);Gtk.main()
    return 0 if result.get('readback_ok') and result.get('frames',0)>1 and not errors else 1

if __name__=='__main__': raise SystemExit(main())
