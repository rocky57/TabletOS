#!/usr/bin/env python3
"""Aurora dev2: native GTK layout, gestures and window selection.
SPDX-License-Identifier: GPL-3.0-or-later
Keep upstream lock/auth, notification policy and compositor APIs.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

GESTURE_MARK='Aurora native home gestures ready'
CONTROL_MARK='Aurora native control center ready'
WINDOW_MARK='Aurora native window selector ready'
GESTURE_POLICY=r'''
static int
 aurora_swipe_direction (double dx, double dy)
{
  double ax = dx < 0 ? -dx : dx;
  double ay = dy < 0 ? -dy : dy;
  /* Reject taps, vertical Home drags, diagonals and ambiguous distances. */
  if (ax < 48.0 || ax <= 2.0 * ay)
    return 0;
  return dx < 0 ? 1 : -1;
}
'''


def one(items, desc):
    if len(items)!=1: raise ValueError(f'Expected exactly one {desc}, found {len(items)}')
    return items[0]


def replace(s,old,new):
    if s.count(old)!=1: raise ValueError('Native experience anchor mismatch: '+repr(old[:110]))
    return s.replace(old,new,1)


def xml(s):
    return ET.fromstring(s,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))


def dump(root):
    ET.indent(root,space='  ')
    return '<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(root,encoding='unicode')+'\n'


def obj(root,id_):
    return one([x for x in root.iter('object') if x.get('id')==id_],id_)


def template(root,name):
    return one(root.findall(f"template[@class='{name}']"),name)


def parent(root,node):
    return one([x for x in root.iter() if node in list(x)],'parent')


def prop(node,k,v):
    p=node.findall(f"property[@name='{k}']")
    if p:
        p=one(p,k)
        # Never change an existing binding by converting it into a literal.
        if 'bind-source' in p.attrib:raise ValueError('Refuse to replace binding '+k)
        p.text=str(v)
    else:
        p=ET.Element('property',name=k);p.text=str(v);node.insert(0,p)


def style(node,name):
    st=node.find('style')
    if st is None:st=ET.SubElement(node,'style')
    if st.find(f"class[@name='{name}']") is not None:raise ValueError('Already patched '+name)
    ET.SubElement(st,'class',name=name)


def contract(root):
    # Existing signal handlers, GTK IDs, bindings and reference properties must survive.
    return ({(n.tag,n.get('class',''),n.get('id')) for n in root.iter() if n.get('id')},
            {tuple(sorted(n.attrib.items())) for n in root.iter('signal')},
            {tuple(sorted(n.attrib.items()))+(('text',n.text or ''),) for n in root.iter('property') if 'bind-source' in n.attrib})


def check_contract(before,after,added_signals=()):
    b=contract(before);a=contract(after)
    if b[0]!=a[0] or b[2]-a[2] or b[1]-a[1]:raise ValueError('Lost original GTK object, binding or signal')
    if {dict(s).get('handler') for s in a[1]-b[1]}!=set(added_signals):raise ValueError('Unexpected callback change')


def child(parent_,klass,props):
    wrapper=ET.SubElement(parent_,'child');widget=ET.SubElement(wrapper,'object',{'class':klass})
    for k,v in props.items():prop(widget,k,v)
    return wrapper,widget


def home_ui(s):
    root=xml(s);before=xml(s)
    for key in ('evbox_home_bar','powerbar'):
        node=obj(root,key)
        if node.find("property[@name='height-request']").text!='15':raise ValueError('Home bar contract changed')
        prop(node,'height-request',22)
    prop(obj(root,'powerbar'),'width-request',184)
    style(obj(root,'home_bar'),'aurora-home-handle')
    check_contract(before,root);return dump(root)


def overview_ui(s):
    root=xml(s);before=xml(s);tpl=template(root,'PhoshOverview');carousel=obj(root,'carousel_running_activities')
    prop(carousel,'spacing',12);prop(carousel,'reveal-duration',160)
    nav=ET.Element('child');box=ET.SubElement(nav,'object',{'class':'GtkBox'})
    for k,v in {'orientation':'horizontal','spacing':8,'margin-start':12,'margin-end':12,'margin-top':4,'margin-bottom':4}.items():prop(box,k,v)
    ET.SubElement(box,'property',{'name':'visible','bind-source':'PhoshOverview','bind-property':'has-activities','bind-flags':'sync-create'})
    style(box,'aurora-window-selector')
    for direction,label,tip in [('prev','\u2039','Poprzednie okno'),('next','\u203a','Nastepne okno')]:
        if direction=='next':
            _,title=child(box,'GtkLabel',{'visible':1,'label':'Otwarte aplikacje','hexpand':1,'halign':'center'});style(title,'aurora-section-title')
        _,button=child(box,'GtkButton',{'visible':1,'label':label,'tooltip-text':tip,'focus-on-click':0,'width-request':48,'height-request':36})
        ET.SubElement(button,'signal',{'name':'clicked','handler':'on_aurora_'+direction+'_clicked','object':'PhoshOverview','swapped':'yes'})
    tpl.insert(list(tpl).index(parent(root,carousel)),nav)
    check_contract(before,root,('on_aurora_prev_clicked','on_aurora_next_clicked'));return dump(root)


def settings_ui(s):
    root=xml(s);before=xml(s);tpl=template(root,'PhoshSettings');box=obj(root,'box')
    style(tpl,'aurora-control-center');style(box,'aurora-control-columns')
    for k,v in {'spacing':12,'margin-start':10,'margin-end':10,'margin-top':8,'margin-bottom':8}.items():prop(box,k,v)
    ET.SubElement(box,'signal',{'name':'size-allocate','handler':'on_aurora_settings_allocate','object':'PhoshSettings','swapped':'yes'})
    controls=obj(root,'box_settings');sliders=obj(root,'box_sliders');notifications=obj(root,'box_bottom_half')
    for node,name in [(controls,'aurora-control-card'),(sliders,'aurora-sliders'),(notifications,'aurora-notifications-card')]:
        style(node,name);prop(node,'spacing',8)
    # Preserve the existing notification visibility binding on box_bottom_half.
    # Both sections keep every upstream child and all actions.
    outer=parent(root,parent(root,box))
    if outer.get('class')!='HdyClamp':raise ValueError('Unexpected control center clamp')
    prop(outer,'maximum-size',920)
    for clamp in tpl.iter('object'):
        if clamp.get('class')=='HdyClamp' and clamp is not outer:
            prop(clamp,'maximum-size',520);prop(clamp,'hexpand',1)
    header=ET.Element('child');label=ET.SubElement(header,'object',{'class':'GtkLabel'})
    for k,v in {'visible':1,'label':'Centrum sterowania','halign':'start','margin-start':4,'margin-bottom':2}.items():prop(label,k,v)
    style(label,'aurora-section-title')
    controls.insert(list(controls).index(one(controls.findall('child')[:1],'first controls child')),header)
    prop(obj(root,'stack_notifications'),'transition-duration',160)
    check_contract(before,root,('on_aurora_settings_allocate',));return dump(root)


def quick_ui(s):
    root=xml(s);before=xml(s);box=obj(root,'box')
    if box.get('class')!='PhoshQuickSettingsBox':raise ValueError('Unexpected quick settings container')
    prop(box,'max-columns',4);prop(box,'spacing',10);style(box,'aurora-quick-controls')
    children=box.findall('child');mapping={}
    for node in children:
        control=one(node.findall("object[@class='PhoshQuickSetting']"),'quick setting')
        key=one(control.findall("property[@name='status-icon']"),'status icon').text
        if key in mapping:raise ValueError('Duplicate quick setting '+str(key))
        mapping[key]=node
    priority=('wifiinfo','btinfo','rotateinfo','batteryinfo')
    if not set(priority)<=set(mapping):raise ValueError('Missing tablet quick settings')
    for node in children:box.remove(node)
    for k in priority:box.append(mapping[k])
    for key,node in mapping.items():
        if key not in priority:box.append(node)
    check_contract(before,root);return dump(root)


def lock_security_contract(root):
    pin=obj(root,'entry_pin');submit=obj(root,'btn_submit');pad=obj(root,'keypad')
    fields=('visibility','buffer','input-purpose','can-focus')
    pin_props=tuple((k,one(pin.findall(f"property[@name='{k}']"),k).text) for k in fields)
    submit_props=tuple((k,one(submit.findall(f"property[@name='{k}']"),k).text) for k in ('sensitive',))
    pad_props=tuple((k,one(pad.findall(f"property[@name='{k}']"),k).text) for k in ('entry','start-action','end-action'))
    return (pin_props,submit_props,pad_props,tuple(sorted(template(root,'PhoshLockscreen').find('initial-focus').attrib.items())),obj(root,'pin_buffer').get('class'),contract(root))


def lock_ui(s):
    root=xml(s);before=xml(s);locked=lock_security_contract(root)
    if dict(locked[0]).get('visibility')!='0' or dict(locked[0]).get('buffer')!='pin_buffer' or locked[4]!='GcrSecureEntryBuffer':raise ValueError('Unexpected secure PIN contract')
    tpl=template(root,'PhoshLockscreen');style(tpl,'aurora-lockscreen')
    prop(obj(root,'carousel'),'animation-duration',240);prop(obj(root,'deck'),'transition-duration',240)
    date=obj(root,'box_datetime');prop(date,'spacing',8);style(date,'aurora-lock-clock-card')
    style(obj(root,'box_unlock'),'aurora-lock-pin-card')
    style(obj(root,'lbl_clock'),'aurora-lock-clock');style(obj(root,'lbl_date'),'aurora-lock-date')
    prop(obj(root,'entry_pin'),'margin-top',8);prop(obj(root,'entry_pin'),'margin-bottom',8)
    # No new actionable widget, no PIN logic, no new input or visibility policy.
    if lock_security_contract(root)!=locked:raise ValueError('Lockscreen security contract changed')
    check_contract(before,root);return dump(root)


HOME_C=GESTURE_POLICY+r'''

static void
on_aurora_drag_begin (GtkGestureDrag *gesture, double x, double y, PhoshHome *self)
{
  self->aurora_drag_claimed = FALSE;
}

static void
on_aurora_drag_update (GtkGestureDrag *gesture, double dx, double dy, PhoshHome *self)
{
  PhoshShell *shell = phosh_shell_get_default ();
  if (self->aurora_drag_claimed)
    return;
  if (phosh_shell_get_locked (shell) || self->state == PHOSH_HOME_STATE_TRANSITION ||
      phosh_drag_surface_is_moving (PHOSH_DRAG_SURFACE (self)))
    return;
  if (aurora_swipe_direction (dx, dy) == 0)
    return;
  self->aurora_drag_claimed = gtk_gesture_set_state (GTK_GESTURE (gesture), GTK_EVENT_SEQUENCE_CLAIMED);
  if (self->aurora_drag_claimed) {
    gtk_gesture_set_state (self->click_gesture, GTK_EVENT_SEQUENCE_DENIED);
    gtk_gesture_set_state (self->osk_toggle_long_press, GTK_EVENT_SEQUENCE_DENIED);
  }
}

static void
on_aurora_drag_end (GtkGestureDrag *gesture, double dx, double dy, PhoshHome *self)
{
  PhoshShell *shell = phosh_shell_get_default ();
  PhoshOskManager *osk;
  int direction = aurora_swipe_direction (dx, dy);
  gboolean claimed = self->aurora_drag_claimed;
  self->aurora_drag_claimed = FALSE;
  if (!claimed || !direction || phosh_shell_get_locked (shell) ||
      self->state == PHOSH_HOME_STATE_TRANSITION ||
      phosh_drag_surface_is_moving (PHOSH_DRAG_SURFACE (self)))
    return;
  osk = phosh_shell_get_osk_manager (shell);
  /* A horizontal back swipe hides an open keyboard before switching windows. */
  if (direction > 0 && phosh_osk_manager_get_visible (osk)) {
    phosh_osk_manager_set_visible (osk, FALSE);
    return;
  }
  phosh_overview_aurora_switch (self->overview, direction,
                                self->state == PHOSH_HOME_STATE_UNFOLDED);
}
'''


def home_c(s):
    s=replace(s,'  GSettings             *phosh_settings;','  GSettings             *phosh_settings;\n  GtkGesture            *aurora_drag;\n  gboolean               aurora_drag_claimed;')
    anchor='static void\nphosh_home_constructed (GObject *object)'
    s=replace(s,anchor,HOME_C+'\n\n'+anchor)
    s=replace(s,'  g_object_set_data (G_OBJECT (self->osk_toggle_long_press), "phosh-home", self);','''  g_object_set_data (G_OBJECT (self->osk_toggle_long_press), "phosh-home", self);
  self->aurora_drag = gtk_gesture_drag_new (self->evbox_home_bar);
  gtk_gesture_single_set_touch_only (GTK_GESTURE_SINGLE (self->aurora_drag), TRUE);
  gtk_event_controller_set_propagation_phase (GTK_EVENT_CONTROLLER (self->aurora_drag), GTK_PHASE_BUBBLE);
  g_signal_connect (self->aurora_drag, "drag-begin", G_CALLBACK (on_aurora_drag_begin), self);
  g_signal_connect (self->aurora_drag, "drag-update", G_CALLBACK (on_aurora_drag_update), self);
  g_signal_connect (self->aurora_drag, "drag-end", G_CALLBACK (on_aurora_drag_end), self);
  g_message ("'''+GESTURE_MARK+'''");''')
    s=replace(s,'  g_clear_object (&self->settings);','  g_clear_object (&self->aurora_drag);\n  g_clear_object (&self->settings);')
    return s


OVERVIEW_C=r'''
/* Select only actual Wayland windows; never switch on the lockscreen. */
gboolean
phosh_overview_aurora_switch (PhoshOverview *self, int direction, gboolean overview_visible)
{
  PhoshOverviewPrivate *priv;
  g_autoptr (GList) children = NULL;
  g_autoptr (GPtrArray) windows = NULL;
  int active = -1, selected = -1, target;
  PhoshActivity *activity;
  PhoshToplevel *toplevel;

  g_return_val_if_fail (PHOSH_IS_OVERVIEW (self), FALSE);
  if (phosh_shell_get_locked (phosh_shell_get_default ()) ||
      (direction != 1 && direction != -1))
    return FALSE;
  priv = phosh_overview_get_instance_private (self);
  children = gtk_container_get_children (GTK_CONTAINER (priv->carousel_running_activities));
  windows = g_ptr_array_new ();
  for (GList *l = children; l; l = l->next) {
    activity = PHOSH_ACTIVITY (l->data);
    toplevel = phosh_overview_get_toplevel_from_activity (self, activity);
    if (!toplevel)
      continue;
    if (phosh_toplevel_is_activated (toplevel))
      active = windows->len;
    if (activity == priv->activity)
      selected = windows->len;
    g_ptr_array_add (windows, activity);
  }
  if (windows->len < 2)
    return FALSE;
  if (active < 0)
    active = selected;
  if (active < 0)
    target = direction > 0 ? 0 : (int) windows->len - 1;
  else
    target = (active + direction + (int) windows->len) % (int) windows->len;
  activity = g_ptr_array_index (windows, target);
  toplevel = phosh_overview_get_toplevel_from_activity (self, activity);
  if (!toplevel)
    return FALSE;
  if (overview_visible) {
    /* Existing activation and folding path, including thumbnail transition. */
    on_activity_clicked (self, activity);
  } else {
    /* Folded surface: do not create an overview thumbnail or reopen the shell. */
    phosh_toplevel_activate (toplevel, phosh_wayland_get_wl_seat (phosh_wayland_get_default ()));
    phosh_splash_manager_lower_all (priv->splash_manager);
  }
  g_debug ("Aurora native window switch");
  return TRUE;
}

static void
on_aurora_prev_clicked (PhoshOverview *self)
{
  phosh_overview_aurora_switch (self, -1, TRUE);
}

static void
on_aurora_next_clicked (PhoshOverview *self)
{
  phosh_overview_aurora_switch (self, 1, TRUE);
}
'''


def overview_c(s):
    anchor='static void\nphosh_overview_class_init (PhoshOverviewClass *klass)'
    s=replace(s,anchor,OVERVIEW_C+'\n\n'+anchor)
    anchor='  gtk_widget_class_bind_template_callback (widget_class, on_page_changed);'
    s=replace(s,anchor,anchor+'\n  gtk_widget_class_bind_template_callback (widget_class, on_aurora_prev_clicked);\n  gtk_widget_class_bind_template_callback (widget_class, on_aurora_next_clicked);')
    anchor='  gtk_widget_init_template (GTK_WIDGET (self));'
    return replace(s,anchor,anchor+'\n  g_message ("'+WINDOW_MARK+'");')


SETTINGS_C=r'''
static void
on_aurora_settings_allocate (PhoshSettings *self, GtkAllocation *allocation, GtkWidget *box)
{
  GtkOrientation desired = GTK_ORIENTATION_VERTICAL;
  /* Only the unlocked desktop gets a two-column control center. Existing
   * on-lockscreen visibility and status-page permissions remain intact. */
  if (!self->on_lockscreen && allocation->width >= 680)
    desired = GTK_ORIENTATION_HORIZONTAL;
  if (gtk_orientable_get_orientation (GTK_ORIENTABLE (box)) != desired)
    gtk_orientable_set_orientation (GTK_ORIENTABLE (box), desired);
}
'''


def settings_c(s):
    anchor='static void\nphosh_settings_class_init (PhoshSettingsClass *klass)'
    s=replace(s,anchor,SETTINGS_C+'\n\n'+anchor)
    anchor='  gtk_widget_class_bind_template_callback (widget_class, update_drag_handle_offset);'
    s=replace(s,anchor,anchor+'\n  gtk_widget_class_bind_template_callback (widget_class, on_aurora_settings_allocate);')
    anchor='  gtk_widget_init_template (GTK_WIDGET (self));'
    return replace(s,anchor,anchor+'\n  g_message ("'+CONTROL_MARK+'");')


def favorites(s):
    # Keep the XML schema and all key types. Change default only; never dconf user values.
    root=xml(s);schema=one(root.findall("schema[@id='mobi.phosh.shell']"),'shell schema')
    key=one(schema.findall("key[@name='favorites']"),'favorites key')
    node=one(key.findall('default'),'favorites default')
    if 'firefox-esr.desktop' not in node.text:raise ValueError('Unexpected upstream favorites')
    node.text="['brave-browser.desktop', 'tabletos-google-gmail.desktop', 'tabletos-google-drive.desktop', 'tabletos-youtube.desktop', 'tabletos-update.desktop']"
    return dump(root)


CSS=r'''
/* Aurora dev2: native home, task selector, control center and lockscreen. */
.aurora-home-handle { padding: 0; }
.aurora-window-selector { background-color: rgba(15,27,44,0.82); border-radius: 14px; padding: 2px 6px; }
.aurora-window-selector button { border-radius: 12px; font-size: 19px; }
.aurora-section-title { font-weight: bold; font-size: 15px; }
.aurora-control-center { color: #f5f8ff; }
.aurora-control-card, .aurora-notifications-card {
  background-color: #20334c; border-radius: 20px; padding: 12px;
  border: 1px solid rgba(255,255,255,0.12);
}
.aurora-quick-controls phosh-quick-setting { border-radius: 18px; }
.aurora-quick-controls phosh-quick-setting:checked { background-color: #315f92; }
.aurora-sliders scale trough { border-radius: 10px; }
.aurora-sliders scale highlight { background-color: #7aaee6; border-radius: 10px; }
.aurora-notifications-card .phosh-notification-tray { border-radius: 16px; }
.aurora-lockscreen .aurora-lock-clock { color: #f5f8ff; }
.aurora-lockscreen .aurora-lock-date { color: #e3ebfa; }
.aurora-lockscreen .aurora-lock-pin-card { border-radius: 20px; }
.aurora-lockscreen .phosh-lockscreen-pin { border-radius: 14px; }
.aurora-lockscreen button.pin-submit { border-radius: 18px; }
'''


TRANSFORMS={
 'src/ui/home.ui':home_ui,
 'src/home.h':lambda s:replace(s,'#define PHOSH_HOME_BAR_HEIGHT 15','#define PHOSH_HOME_BAR_HEIGHT 22'),
 'src/home.c':home_c,
 'src/ui/overview.ui':overview_ui,
 'src/overview.h':lambda s:replace(s,'G_END_DECLS','gboolean phosh_overview_aurora_switch (PhoshOverview *self, int direction, gboolean overview_visible);\n\nG_END_DECLS'),
 'src/overview.c':overview_c,
 'src/ui/settings.ui':settings_ui,
 'src/settings.c':settings_c,
 'src/ui/quick-settings.ui':quick_ui,
 'src/ui/lockscreen.ui':lock_ui,
 'data/mobi.phosh.shell.gschema.xml':favorites,
}


def changes(root):
    result={}
    for name,fn in TRANSFORMS.items():
        p=Path(root)/name
        if p.is_symlink() or not p.is_file():raise ValueError('Missing original source: '+name)
        old=p.read_text();new=fn(old)
        if old==new:raise ValueError('No native experience change '+name)
        result[name]=(old,new)
    return result
