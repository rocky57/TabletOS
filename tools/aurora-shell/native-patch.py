#!/usr/bin/env python3
"""TabletOS Aurora 0.8.0-dev2: targeted native Phosh 0.59.0 source changes.
SPDX-License-Identifier: GPL-3.0-or-later
Native layout and gestures; no authentication, lockscreen policy, power or compositor logic changes.
"""
import argparse
import difflib
import hashlib
import json
import runpy
from pathlib import Path
import xml.etree.ElementTree as ET

BASE='0.59.0'
RELEASE='0.8.0-dev2'
EXPERIENCE=runpy.run_path(str(Path(__file__).with_name('native-experience.py')))
MARK='Aurora Shell 0.8.0-dev2 native app grid ready'
FILES=('src/ui/app-grid.ui','src/ui/app-grid-base-button.ui','src/app-grid.c','src/stylesheet/adwaita-dark.css')
CSS='''
/* TabletOS Aurora native overview 0.8.0-dev2; high contrast unchanged. */
phosh-app-grid.aurora-native-grid {
  background-image: linear-gradient(135deg, #16263e, #25415a);
  color: #f5f8ff;
}
.aurora-native-title {
  font-size: 19px;
  font-weight: bold;
  color: #f5f8ff;
  margin: 6px 12px 0px;
}
.aurora-native-grid .phosh-search-bar {
  border-radius: 16px;
  padding: 7px 14px;
  background-color: rgba(15, 27, 44, 0.82);
  border: 1px solid rgba(255,255,255,0.16);
}
.aurora-native-grid phosh-app-grid-button button,
.aurora-native-grid phosh-app-grid-folder-button button {
  font-size: 13px;
  border-radius: 16px;
  padding: 4px;
}
.aurora-native-grid phosh-app-grid-button button:hover,
.aurora-native-grid phosh-app-grid-folder-button button:hover {
  background-color: rgba(255,255,255,0.13);
}
.aurora-native-grid .aurora-native-dock {
  background-color: rgba(12, 23, 38, 0.86);
  border: 1px solid rgba(255,255,255,0.16);
  border-radius: 22px;
  padding: 5px 8px;
  margin: 4px 12px 8px;
}
/* Native quick settings keep existing controls, states and actions. */
phosh-quick-setting { border-radius: 16px; }
'''

def expect_one(items,description):
    if len(items)!=1: raise ValueError(f'Expected one {description}, found {len(items)}')
    return items[0]


def object_id(root,id_):
    return expect_one([e for e in root.iter('object') if e.get('id')==id_],id_)


def parent(root,node):
    return expect_one([e for e in root.iter() if node in list(e)],'parent')


def prop(node,name,value):
    items=node.findall(f"property[@name='{name}']")
    if len(items)>1:raise ValueError('Duplicate GTK property '+name)
    if items:items[0].text=str(value)
    else:
        el=ET.Element('property',name=name);el.text=str(value)
        # Properties precede child objects and signals in templates.
        node.insert(0,el)


def style(node,name):
    st=node.find('style')
    if st is None:st=ET.SubElement(node,'style')
    if st.find(f"class[@name='{name}']") is not None:raise ValueError('Patch already applied')
    ET.SubElement(st,'class',name=name)


def read_ui(text):
    return ET.fromstring(text,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))


def dump_ui(root):
    ET.indent(root,space='  ')
    return '<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(root,encoding='unicode')+'\n'


def interface_contract(root):
    ids=sorted((n.tag,n.get('class',''),n.get('id')) for n in root.iter() if n.get('id'))
    signals=sorted(tuple(sorted(n.attrib.items())) for n in root.iter('signal'))
    return ids,signals


def grid(text):
    root=read_ui(text); before=interface_contract(root)
    tpl=expect_one(root.findall("template[@class='PhoshAppGrid']"),'PhoshAppGrid template')
    deck=object_id(root,'deck');scroll=object_id(root,'scrolled_window');favs=object_id(root,'favs');rev=object_id(root,'favs_revealer')
    apps=object_id(root,'apps');folder=object_id(root,'folder_apps');search=object_id(root,'search')
    scroll_child=parent(root,scroll);main=parent(root,scroll_child)
    if main.get('class')!='GtkBox' or parent(root,parent(root,main)) is not deck:raise ValueError('Unexpected main app-grid layout')
    old_child=parent(root,rev);old_box=parent(root,old_child)
    if old_box.get('class')!='GtkBox' or scroll not in list(root.iter('object')) or rev not in list(scroll.iter('object')):raise ValueError('Unexpected favorites layout')
    # Native GTK hierarchy, not another launcher or window. Reparent entire
    # revealer, preserving original model, IDs, signal callbacks and search hide.
    old_box.remove(old_child)
    main.append(old_child)
    dock=parent(root,parent(root,favs))
    if dock.get('class')!='GtkBox' or dock not in list(rev.iter('object')):raise ValueError('Unexpected dock container')
    for child in list(dock.findall('child')):
        if child.find("object[@class='GtkSeparator']") is not None:dock.remove(child)
    style(dock,'aurora-native-dock')
    favchild=parent(root,favs);dock.remove(favchild)
    outer=ET.SubElement(dock,'child');dscroll=ET.SubElement(outer,'object',{'class':'GtkScrolledWindow'})
    for k,v in {'visible':1,'hexpand':1,'vexpand':0,'hscrollbar-policy':'never','vscrollbar-policy':'automatic','propagate-natural-height':1,'max-content-height':132,'shadow-type':'none'}.items():prop(dscroll,k,v)
    dscroll.append(favchild)
    for flow,maxcol in ((apps,8),(folder,8),(favs,6)):
        for k,v in {'max-children-per-line':maxcol,'min-children-per-line':1,'column-spacing':10,'row-spacing':10,'margin-start':8,'margin-end':8}.items():prop(flow,k,v)
    prop(favs,'margin-top',3);prop(favs,'margin-bottom',3)
    prop(search,'max-width-chars',48)
    # Brand title inserted in the main page only, not lock/auth dialogs.
    header=ET.Element('child');label=ET.SubElement(header,'object',{'class':'GtkLabel'})
    for k,v in {'visible':1,'label':'Aurora','halign':'start','can-focus':0}.items():prop(label,k,v)
    style(label,'aurora-native-title')
    first=expect_one([x for x in main.findall('child') if search in list(x.iter('object'))],'search row')
    main.insert(list(main).index(first),header)
    style(tpl,'aurora-native-grid')
    if interface_contract(root)!=before:raise ValueError('Original IDs or signal callbacks changed')
    return dump_ui(root)


def base_button(text):
    root=read_ui(text);before=interface_contract(root)
    tpl=expect_one(root.findall("template[@class='PhoshAppGridBaseButton']"),'base template')
    clamp=expect_one([n for n in tpl.iter('object') if n.get('class')=='PhoshClamp'],'app tile clamp')
    prop(clamp,'natural-size',96);prop(clamp,'width-request',96)
    box=object_id(root,'box');prop(box,'spacing',8)
    if interface_contract(root)!=before:raise ValueError('Base interface contract changed')
    return dump_ui(root)


def native_c(text):
    old='  toggle_favorites_revealer (self);\n}\n\n\nstatic void\nphosh_app_grid_dispose'
    if text.count(old)!=1:raise ValueError('Native app-grid init anchor changed')
    # A real compiled C marker, plus a native bounded dock width policy.
    new='''  toggle_favorites_revealer (self);
  /* Aurora: retain model callbacks, dynamically flow favorites in up to 6 columns. */
  gtk_flow_box_set_max_children_per_line (GTK_FLOW_BOX (priv->favs), 6);
  g_message ("'''+MARK+'''");
}


static void
phosh_app_grid_dispose'''
    return text.replace(old,new,1)


def patch(root):
    root=Path(root).resolve()
    if root==Path('/') or not (root/'meson.build').is_file():raise ValueError('Not a Phosh source tree')
    meson=(root/'meson.build').read_text()
    if "version: '0.59.0'" not in meson:raise ValueError('Only upstream 0.59.0 is supported by this patch')
    changes={}
    for file,fn in zip(FILES,(grid,base_button,native_c,lambda x: x+CSS+EXPERIENCE['CSS'] if 'TabletOS Aurora native overview' not in x else (_ for _ in ()).throw(ValueError('CSS already patched')))):
        p=root/file
        if p.is_symlink():raise ValueError('Unexpected symlink '+file)
        old=p.read_text();new=fn(old)
        if old==new:raise ValueError('No source change '+file)
        changes[file]=(old,new)
    changes.update(EXPERIENCE['changes'](root))
    # All transformations validated before touching the source tree.
    for file,(old,new) in changes.items():(root/file).write_text(new)
    return {f:{'before':hashlib.sha256(a.encode()).hexdigest(),'after':hashlib.sha256(b.encode()).hexdigest()} for f,(a,b) in changes.items()}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);args=ap.parse_args()
    print(json.dumps({'release':RELEASE,'changes':patch(args.source)},indent=2))
