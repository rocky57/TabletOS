#!/usr/bin/env python3
"""Forky-only layout overlay; preserve the landscape arrangement and input OTA."""
MARK = '# TABLETOS_FORKY_PORTRAIT_074'

# Pure geometry. Discrete profiles prevent allocation/rotation feedback loops.
POLICY = '''# TABLETOS_FORKY_PORTRAIT_074
MODERN_PORTRAIT_DOCK = ('apps','files','internet','youtube','settings')
MODERN_PORTRAIT_DOCK_SMALL = ('apps','files','internet','settings')


def modern_forky_portrait_policy(width,height):
    if width<=0 or height<=width:return None
    if width>=600:
        columns,icon,tile_w,tile_h,dock_icon,dock_tile=4,58,108,88,46,54
    elif width>=360:
        columns,icon,tile_w,tile_h,dock_icon,dock_tile=3,50,94,80,40,48
    else:
        columns,icon,tile_w,tile_h,dock_icon,dock_tile=2,48,92,78,36,44
    ids=MODERN_PORTRAIT_DOCK if width>=320 else MODERN_PORTRAIT_DOCK_SMALL
    # Includes the portrait dock CSS border/padding and spare viewport pixels.
    dock_width=min(max(1,width-24),len(ids)*dock_tile+(len(ids)-1)*4+28)
    return {'columns':columns,'icon':icon,'tile_w':tile_w,'tile_h':tile_h,
            'dock_icon':dock_icon,'dock_tile':dock_tile,'dock_ids':ids,
            'dock_width':dock_width,'grid_width':columns*tile_w+(columns-1)*8,
            'narrow':width<600}


'''

# Applied only on a policy transition. Base SVG images stay in the original
# cache; scaled copies are cheap, bounded, and do not change the landscape cache.
ADAPT = '''        portrait=modern_forky_portrait_policy(width,height)
        if portrait and getattr(window,'modern_catalog_custom_dock',False):
            ids=tuple(b.modern_id for b in dock.get_children())[:len(portrait['dock_ids'])]
            portrait['dock_ids']=ids
            portrait['dock_width']=min(max(1,width-24),len(ids)*portrait['dock_tile']+max(0,len(ids)-1)*4+28)
        context=window.get_style_context()
        if portrait:context.add_class('forky-portrait')
        else:context.remove_class('forky-portrait')
        # Avoid side-by-side clock/three-ring natural widths in portrait.
        side.set_orientation(Gtk.Orientation.VERTICAL if portrait else (Gtk.Orientation.VERTICAL if not compact or policy['stack'] else Gtk.Orientation.HORIZONTAL))
        side.set_halign(Gtk.Align.CENTER if portrait else Gtk.Align.FILL)
        meters.set_visible(not bool(portrait))
        clocks.set_halign(Gtk.Align.CENTER if portrait else Gtk.Align.FILL)
        for label in (clock,date,status):label.set_xalign(.5 if portrait else 0)
        status.set_line_wrap(bool(portrait));status.set_max_width_chars(32 if portrait else -1)
        date.set_max_width_chars(28 if portrait else -1)
        date.set_ellipsize(Pango.EllipsizeMode.END if portrait else Pango.EllipsizeMode.NONE)
        if portrait:
            top_status.set_visible(not portrait['narrow'])
        else:top_status.set_visible(True)
        grid.set_halign(Gtk.Align.CENTER if portrait else Gtk.Align.FILL)
        grid.set_size_request(portrait['grid_width'] if portrait else -1,-1)
        for child in grid.get_children():
            b=child.get_child();base=cache[(b.modern_id,66)]
            size=portrait['icon'] if portrait else 66
            b.modern_image.set_from_pixbuf(base.scale_simple(size,size,GdkPixbuf.InterpType.BILINEAR) if portrait else base)
            b.set_size_request(portrait['tile_w'] if portrait else 108,portrait['tile_h'] if portrait else 92)
            b.set_halign(Gtk.Align.CENTER if portrait else Gtk.Align.FILL)
            b.modern_text.set_width_chars(1 if portrait else -1)
            b.modern_text.set_max_width_chars(10 if portrait else 13)
        for b in dock.get_children():
            # Keep all ten buttons and their handlers; only visibility changes.
            visible=not portrait or b.modern_id in portrait['dock_ids']
            b.set_no_show_all(not visible);b.set_visible(visible)
            base=cache[(b.modern_id,54)]
            size=portrait['dock_icon'] if portrait else 54
            b.modern_image.set_from_pixbuf(base.scale_simple(size,size,GdkPixbuf.InterpType.BILINEAR) if portrait else base)
            b.set_size_request(portrait['dock_tile'] if portrait else 58,portrait['dock_tile']+2 if portrait else 60)
        dock_scroll.set_halign(Gtk.Align.CENTER if portrait else Gtk.Align.FILL)
        dock_scroll.set_size_request(portrait['dock_width'] if portrait else -1,-1)
        dock_scroll.get_hadjustment().set_value(0)
        dock.set_spacing(4 if compact else 8)
'''

TRACE = '''    # Record actual mapped sizes, not screenshots or app titles. A bounded
    # timer runs after GTK allocation has settled, and is cancelled on close.
    pending_trace=[0]
    def record_layout():
        pending_trace[0]=0
        if '--smoke-test' in sys.argv or not window.get_mapped():return False
        try:
            runtime=Path(os.environ['XDG_RUNTIME_DIR'])
            if runtime.stat().st_uid!=os.getuid():return False
            w,h,mw,mh,cols,_fits=modern_layout_metrics(window,grid,scroll,dock_scroll)
            visible=[b for b in dock.get_children() if b.get_visible()]
            data={'window_width':w,'window_height':h,'monitor_width':mw,'monitor_height':mh,
                  'columns':cols,'dock_width':dock_scroll.get_allocated_width(),
                  'dock_height':dock_scroll.get_allocated_height(),'dock_icons':len(visible),
                  'grid_icon':next((c.get_child().modern_image.get_pixbuf().get_width() for c in grid.get_children() if c.get_visible()),0),
                  'dock_icon':visible[0].modern_image.get_pixbuf().get_width() if visible else 0}
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w',prefix='.layout-',dir=runtime,delete=False) as f:
                tmp=Path(f.name);json.dump(data,f);f.write('\\n')
            try:tmp.replace(runtime/'tabletos-layout.json')
            finally:tmp.unlink(missing_ok=True)
        except (OSError,ValueError,KeyError,AttributeError,TypeError):pass
        return False
    def schedule_trace(*_):
        if pending_trace[0]:GLib.source_remove(pending_trace[0])
        pending_trace[0]=GLib.timeout_add(220,record_layout)
    def stop_layout(*_):
        if pending_trace[0]:GLib.source_remove(pending_trace[0]);pending_trace[0]=0
        if pending_layout[0]:GLib.source_remove(pending_layout[0]);pending_layout[0]=0
    window.connect('size-allocate',schedule_trace)
    window.connect('destroy',stop_layout)
'''


def once(text,old,new):
    if text.count(old)!=1:raise ValueError('Portrait source anchor mismatch: '+repr(old[:180]))
    return text.replace(old,new,1)


def launcher_overlay(text):
    if MARK in text:return text
    text=once(text,'def modern_screen_policy(width, height):',POLICY+'def modern_screen_policy(width, height):')
    # Keep the existing function and every landscape return value unchanged.
    text=once(text,"    if compact:\n        columns = max(2, min(4, (width - 100) // 116))",
        "    if portrait:\n        columns = modern_forky_portrait_policy(width,height)['columns']\n    elif compact:\n        columns = max(2, min(4, (width - 100) // 116))")
    # Theme CSS is an f-string. Escape the literal braces and keep every theme.
    anchor='#tabletos-modern .modern-dock {{ border-radius: 25px; padding: 7px 15px; }}'
    text=once(text,anchor,anchor+'''\n#tabletos-modern.forky-portrait .modern-dock {{ border-radius: 22px; padding: 6px 9px; }}
#tabletos-modern.forky-portrait .clock {{ font-size: 46px; }}
#tabletos-modern.forky-portrait .date {{ font-size: 16px; }}
#tabletos-modern.forky-portrait button.modern-app label {{ font-size: 12px; }}''')
    text=once(text,'        v.pack_start(picture(app_id, 54 if dock else 66), False, False, 0)',
        '        b.modern_image=picture(app_id,54 if dock else 66);b.modern_text=None\n        v.pack_start(b.modern_image, False, False, 0)')
    text=once(text,'            text = Gtk.Label(label=label); text.set_max_width_chars(13); text.set_ellipsize(Pango.EllipsizeMode.END); v.pack_start(text, False, False, 0)',
        '            text = Gtk.Label(label=label); text.set_max_width_chars(13); text.set_ellipsize(Pango.EllipsizeMode.END); v.pack_start(text, False, False, 0);b.modern_text=text')
    # Do not choose orientation from the window's stale minimum allocation.
    # In production Home already uses the compositor monitor. For the smoke
    # portrait window the monitor is deliberately portrait as well.
    text=once(text,'        # Query the monitor even if GTK\'s natural size is wider than it.\n        if home:',
        '        # Query the monitor even if GTK\'s natural size is wider than it.\n        if home or \'--portrait-test\' in sys.argv:')
    text=once(text,'        key=tuple(policy.values())',
        "        portrait_profile=modern_forky_portrait_policy(width,height)\n        key=(tuple(policy.values()),tuple(portrait_profile.values()) if portrait_profile else None)")
    text=once(text,'        dock.set_spacing(4 if compact else 8)\n    pending_layout=[False]',ADAPT+'    pending_layout=[0]')
    text=once(text,'''        pending_layout[0]=True
        def run():
            pending_layout[0]=False; adapt(); return False
        GLib.idle_add(run)
    overlay=Gtk.Overlay();overlay.add(page)''','''        def run():
            pending_layout[0]=0; adapt(); return False
        pending_layout[0]=GLib.timeout_add(90,run)
'''+TRACE+'    overlay=Gtk.Overlay();overlay.add(page)')
    text=once(text,'    window.modern_layout = lambda: modern_layout_metrics(window,grid,scroll,dock_scroll)',
        '    window.modern_dock_scroll=dock_scroll\n    window.modern_layout = lambda: modern_layout_metrics(window,grid,scroll,dock_scroll)')
    # Add real GTK assertions on visible icons/size/fit, not just a policy test.
    # Do not alter the existing landscape frame/6-column gate.
    text=once(text,"            assert window.modern_layout_policy['portrait'] and window.modern_layout_policy['bottom']>=40",
        """            assert window.modern_layout_policy['portrait'] and window.modern_layout_policy['bottom']>=40
            profile=modern_forky_portrait_policy(metrics[2],metrics[3])
            shown=[b for b in dock.get_children() if b.get_visible()]
            assert tuple(b.modern_id for b in shown)==profile['dock_ids']
            assert all(b.modern_image.get_pixbuf().get_width()==profile['dock_icon'] for b in shown)
            assert all(c.get_child().modern_image.get_pixbuf().get_width()==profile['icon'] for c in grid.get_children())
            dock_scroll=window.modern_dock_scroll
            assert isinstance(dock_scroll,Gtk.ScrolledWindow)
            assert dock_scroll.get_allocated_width()<=min(metrics[0],profile['dock_width']+16),dock_scroll.get_allocated_width()
            adj=dock_scroll.get_hadjustment()
            assert adj.get_upper()<=adj.get_page_size()+2,(adj.get_upper(),adj.get_page_size())""")
    text=once(text,'            assert metrics[0]>=1150 and metrics[4]==6 and metrics[5], metrics',
        '''            assert metrics[0]>=1150 and metrics[4]==6 and metrics[5], metrics
            assert all(b.get_visible() and b.modern_image.get_pixbuf().get_width()==54 for b in dock.get_children())
            assert all(c.get_child().modern_image.get_pixbuf().get_width()==66 for c in grid.get_children())''')
    compile(text,'forky-portrait-launcher','exec');return text


def support_overlay(text):
    if MARK in text:return text
    anchor="    for file in ('image-version','shell-version','distribution-suite'):"
    return once(text,anchor,'''    # TABLETOS_FORKY_PORTRAIT_074: only fixed numeric geometry metadata.
    try:
        path=Path(os.environ['XDG_RUNTIME_DIR'])/'tabletos-layout.json'
        if path.stat().st_size>4096:raise ValueError('oversize')
        raw=json.loads(path.read_text())
        keys=('window_width','window_height','monitor_width','monitor_height','columns','dock_width','dock_height','dock_icons','grid_icon','dock_icon')
        safe={k:raw[k] for k in keys if type(raw.get(k)) is int and 0<=raw[k]<=20000}
        sections.append('=== Aurora layout ===\\n'+json.dumps(safe))
    except (OSError,ValueError,TypeError,AttributeError,KeyError):sections.append('=== Aurora layout unavailable ===')
'''+anchor)
