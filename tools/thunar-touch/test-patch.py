#!/usr/bin/env python3
import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).with_name('patch-thunar.py')
spec=importlib.util.spec_from_file_location('touch_patch',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
FIXTURE='''static GObject *
thunar_standard_view_constructor (GType type, guint n, GObjectConstructParam *p);
static GObject *
thunar_standard_view_constructor (GType type, guint n, GObjectConstructParam *p)
{
  GtkWidget *view;
  view = gtk_bin_get_child (GTK_BIN (object));
  return object;
}
'''
class Patch(unittest.TestCase):
 def test_native_scope(self):
  s=m.patch(FIXTURE); self.assertEqual(m.patch(s),s)
  for token in ('gtk_gesture_long_press_new (view)','gtk_gesture_single_set_touch_only','GTK_EVENT_SEQUENCE_CLAIMED','klass->select_path','thunar_standard_view_context_menu (standard_view)','gtk_tree_view_get_path_at_pos'):
   self.assertIn(token,s)
  self.assertNotIn('uinput',s)
  self.assertEqual(s.count(m.MARK),2)
 def test_unknown_rejected(self):
  for bad in ('',FIXTURE.replace('  view = gtk_bin_get_child (GTK_BIN (object));','  other();'),m.MARK):
   with self.assertRaises(ValueError):m.patch(bad)
if __name__=='__main__':unittest.main(verbosity=2)
