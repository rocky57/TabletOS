# Forky: bounded geometry and lock state only, no input/key/screenshot collection.
def modern_forky_trace(window):
    import time
    runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    if not runtime.is_dir():return
    path=runtime/'tabletos-display-history.jsonl'
    screen=window.get_screen();display=Gdk.Display.get_default()
    locked=[None];last=[None];ids=[]
    def record(event):
        try:
            monitors=[]
            for n in range(display.get_n_monitors()):
                mon=display.get_monitor(n);rect=mon.get_geometry()
                monitors.append({'width':rect.width,'height':rect.height,'scale':mon.get_scale_factor()})
            state={'locked':locked[0],'monitors':monitors}
            if state==last[0]:return
            last[0]=state
            line=json.dumps({'at_monotonic':round(time.monotonic(),3),'event':event,**state})
            old=path.read_text().splitlines()[-199:] if path.exists() and path.stat().st_size<=100000 else []
            tmp=path.with_suffix('.tmp');tmp.write_text('\n'.join(old+[line])+'\n');tmp.replace(path)
        except (OSError,ValueError,AttributeError):pass
    def lock_event(_bus,_sender,_path,_interface,_signal,args):
        try:locked[0]=bool(args.unpack()[0]);record('lock')
        except (IndexError,TypeError):pass
    try:
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        sub=bus.signal_subscribe('org.gnome.ScreenSaver','org.gnome.ScreenSaver','ActiveChanged','/org/gnome/ScreenSaver',None,Gio.DBusSignalFlags.NONE,lock_event)
        try:
            result=bus.call_sync('org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive',None,GLib.VariantType.new('(b)'),Gio.DBusCallFlags.NO_AUTO_START,350,None)
            locked[0]=bool(result.unpack()[0])
        except GLib.Error:pass
        ids.extend([screen.connect('size-changed',lambda *_:record('geometry')),screen.connect('monitors-changed',lambda *_:record('monitors'))])
        def cleanup(*_):
            bus.signal_unsubscribe(sub)
            for i in ids:screen.disconnect(i)
            GLib.source_remove(timer)
        def tick():record('geometry');return True
        timer=GLib.timeout_add_seconds(2,tick)
        window.connect('destroy',cleanup);record('startup')
    except (GLib.Error,AttributeError,TypeError):pass
