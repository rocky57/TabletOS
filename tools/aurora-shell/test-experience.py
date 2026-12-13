#!/usr/bin/env python3
"""Portable source-contract tests. Actual GTK build and VM tests run in CI."""
import os,re,runpy,shutil,subprocess,tempfile,unittest,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
E=runpy.run_path(str(HERE/'native-experience.py'))


def prop(name,value):return '<property name="'+name+'">'+value+'</property>'
def ob(name,klass='GtkBox',body=''):
    return '<object class="'+klass+'" id="'+name+'">'+body+'</object>'
def ch(obj):return '<child>'+obj+'</child>'
def tpl(name,body,parent='GtkBox'):
    return '<interface><template class="'+name+'" parent="'+parent+'">'+body+'</template></interface>'


def fixture():
    home=tpl('PhoshHome',ch(ob('evbox_home_bar','GtkEventBox',prop('height-request','15')+ch(ob('home_bar','GtkBox',ch(ob('powerbar','GtkEventBox',prop('height-request','15')+prop('width-request','200'))))))))
    overview=tpl('PhoshOverview',ch(ob('carousel_running_activities','HdyCarousel','<signal name="page-changed" handler="on_page_changed" swapped="yes"/>'))+ch(ob('evbox_app_grid','GtkEventBox',ch(ob('app_grid','PhoshAppGrid')))))
    settings_controls=ob('box_settings','GtkBox',ch('<object class="HdyClamp">'+prop('maximum-size','360')+ch(ob('box_sliders','GtkBox',ch(ob('brightness_settings','PhoshBrightnessSettings'))+ch(ob('audio_settings','PhoshAudioSettings'))))+'</object>')+ch(ob('quick_settings','PhoshQuickSettings')))
    settings_notif=ob('box_bottom_half','GtkBox','<property name="visible" bind-source="PhoshSettings" bind-property="on-lockscreen" bind-flags="sync-create|invert-boolean"/>'+ch(ob('stack_notifications','GtkStack',ch(ob('list_notifications','GtkListBox')))))
    settings=tpl('PhoshSettings',ch(ob('scrolled_window','GtkScrolledWindow',ch('<object class="HdyClamp">'+prop('maximum-size','720')+ch(ob('box','GtkBox',ch(settings_controls)+ch('<object class="HdyClamp">'+prop('maximum-size','360')+ch(settings_notif)+'</object>')))+'</object>'))),'GtkBin')
    quick=tpl('PhoshQuickSettings',ch(ob('box','PhoshQuickSettingsBox',''.join(ch('<object class="PhoshQuickSetting">'+prop('status-icon',k)+f'<signal name="clicked" handler="on_{k}_clicked" object="PhoshQuickSettings" swapped="yes"/></object>') for k in ('wwaninfo','wifiinfo','btinfo','batteryinfo','rotateinfo','vpninfo')))),'GtkBin')
    pin=ob('entry_pin','GtkEntry',prop('visibility','0')+prop('buffer','pin_buffer')+prop('input-purpose','GTK_INPUT_PURPOSE_PASSWORD')+prop('can-focus','1')+'<signal name="changed" handler="input_changed_cb" swapped="yes"/>')
    keypad=ob('keypad','PhoshKeypad',prop('entry','entry_pin')+prop('start-action','btn_keyboard')+prop('end-action','btn_delete'))
    submit=ob('btn_submit','GtkButton',prop('sensitive','0')+'<signal name="clicked" handler="submit_cb" swapped="yes"/>')
    lock=tpl('PhoshLockscreen','<initial-focus name="btn_submit"/>'+ch(ob('carousel','HdyCarousel',prop('animation-duration','400')+ch(ob('deck','HdyDeck',prop('transition-duration','400')+ch(ob('box_datetime','GtkBox',ch(ob('lbl_clock','GtkLabel'))+ch(ob('lbl_date','GtkLabel'))))))+ch(ob('box_unlock','GtkBox',ch(pin)+ch(keypad)+ch(submit))))),'PhoshLayerSurface').replace('</interface>','<object class="GcrSecureEntryBuffer" id="pin_buffer"/></interface>')
    return {'src/ui/home.ui':home,'src/home.h':'#define PHOSH_HOME_BAR_HEIGHT 15\n',
        'src/home.c':'''  GSettings             *phosh_settings;
static void
phosh_home_constructed (GObject *object)
{
  g_object_set_data (G_OBJECT (self->osk_toggle_long_press), "phosh-home", self);
}
static void dispose(void) {
  g_clear_object (&self->settings);
}
''','src/ui/overview.ui':overview,'src/overview.h':'G_END_DECLS\n',
        'src/overview.c':'''static void
phosh_overview_class_init (PhoshOverviewClass *klass)
{
  gtk_widget_class_bind_template_callback (widget_class, on_page_changed);
}
static void init(void) {
  gtk_widget_init_template (GTK_WIDGET (self));
}
''','src/ui/settings.ui':settings,
        'src/settings.c':'''static void
phosh_settings_class_init (PhoshSettingsClass *klass)
{
  gtk_widget_class_bind_template_callback (widget_class, update_drag_handle_offset);
}
static void init(void) {
  gtk_widget_init_template (GTK_WIDGET (self));
}
''','src/ui/quick-settings.ui':quick,'src/ui/lockscreen.ui':lock,
        'data/mobi.phosh.shell.gschema.xml':'''<schemalist><schema id="mobi.phosh.shell" path="/mobi/phosh/shell/"><key name="favorites" type="as"><default>['firefox-esr.desktop']</default></key><key name="other" type="b"><default>true</default></key></schema></schemalist>'''}


class Experience(unittest.TestCase):
    def test_all_modules_transform(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name,data in fixture().items():
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data)
            changes=E['changes'](root)
            self.assertEqual(set(changes),set(E['TRANSFORMS']))
            self.assertTrue(all(x!=y for x,y in changes.values()))
            for name,(before,after) in changes.items():
                if name.endswith('.ui'):E['xml'](after)
                self.assertEqual((root/name).read_text(),before)
    def test_home_geometry_and_handlers(self):
        original=fixture()['src/ui/home.ui'];root=E['xml'](E['home_ui'](original))
        for name in ('evbox_home_bar','powerbar'):self.assertEqual(E['obj'](root,name).find("property[@name='height-request']").text,'22')
        self.assertIn('PHOSH_HOME_BAR_HEIGHT 22',E['TRANSFORMS']['src/home.h']('#define PHOSH_HOME_BAR_HEIGHT 15\n'))
        code=E['home_c'](fixture()['src/home.c']);self.assertIn('gtk_gesture_drag_new',code);self.assertEqual(code.count('phosh_shell_get_locked'),2);self.assertIn('g_clear_object (&self->aurora_drag)',code)
    def test_compiled_gesture_policy(self):
        # Compile and execute the *same* C policy embedded in native home.c.
        cc=shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')
        if not cc:
            if '--require-cc' in sys.argv: self.fail('C compiler missing in CI')
            self.skipTest('No C compiler installed; CI requires it')
        source=E['GESTURE_POLICY']+r'''
#include <assert.h>
int main(void) {
  assert(aurora_swipe_direction(0,0)==0);
  assert(aurora_swipe_direction(47.99,0)==0);
  assert(aurora_swipe_direction(48,0)==-1);
  assert(aurora_swipe_direction(-48,0)==1);
  assert(aurora_swipe_direction(-100,51)==0);
  assert(aurora_swipe_direction(100,50)==0);
  assert(aurora_swipe_direction(-100,-49)==1);
  assert(aurora_swipe_direction(10,-150)==0);
  assert(aurora_swipe_direction(-10,150)==0);
  return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'test.c').write_text(source)
            subprocess.run([cc,'-std=c11','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
    def test_switch_uses_real_toplevels_and_checks_lock(self):
        s=E['overview_c'](fixture()['src/overview.c']);self.assertIn('phosh_toplevel_is_activated',s);self.assertIn('if (!toplevel)',s);self.assertIn('windows->len < 2',s);self.assertIn('phosh_shell_get_locked',s)
        self.assertIn('on_activity_clicked (self, activity)',s);self.assertIn('phosh_toplevel_activate',s)
        root=E['xml'](E['overview_ui'](fixture()['src/ui/overview.ui']));self.assertIn('has-activities',E['dump'](root));self.assertIn('on_aurora_next_clicked',E['dump'](root))
    def test_control_center_bindings_and_priority(self):
        text=fixture()['src/ui/settings.ui'];after=E['settings_ui'](text);self.assertIn('on_aurora_settings_allocate',after)
        root=E['xml'](after);self.assertEqual(E['obj'](root,'box_bottom_half').find("property[@name='visible']").get('bind-flags'),'sync-create|invert-boolean')
        self.assertIn('!self->on_lockscreen',E['SETTINGS_C']);self.assertIn('allocation->width >= 680',E['SETTINGS_C'])
        q=E['xml'](E['quick_ui'](fixture()['src/ui/quick-settings.ui']));box=E['obj'](q,'box');self.assertEqual([x.find("property[@name='status-icon']").text for x in box.iter('object') if x.get('class')=='PhoshQuickSetting'][:4],['wifiinfo','btinfo','rotateinfo','batteryinfo'])
    def test_lock_security_and_reject_bad_pin(self):
        text=fixture()['src/ui/lockscreen.ui'];after=E['lock_ui'](text)
        self.assertEqual(E['lock_security_contract'](E['xml'](text)),E['lock_security_contract'](E['xml'](after)))
        self.assertIn('>240<',after);self.assertIn('aurora-lockscreen',after)
        with self.assertRaises(ValueError):E['lock_ui'](text.replace('name="visibility">0','name="visibility">1'))
    def test_favorites_only_default(self):
        raw=fixture()['data/mobi.phosh.shell.gschema.xml'];s=E['favorites'](raw);self.assertIn('tabletos-google-gmail.desktop',s);self.assertIn('brave-browser.desktop',s);self.assertEqual(E['xml'](raw).find("schema/key[@name='other']/default").text,E['xml'](s).find("schema/key[@name='other']/default").text)
    def test_anchor_drift_fail(self):
        with self.assertRaises(ValueError):E['home_c'](fixture()['src/home.c'].replace('phosh_home_constructed','unknown'))
        with self.assertRaises(ValueError):E['quick_ui'](fixture()['src/ui/quick-settings.ui'].replace('wifiinfo','unknown'))

if __name__=='__main__':
    # unittest must not consume this test-specific flag. Retain the C compiler contract.
    require_cc='--require-cc' in sys.argv
    if require_cc:
        sys.argv.remove('--require-cc')
        if not (shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')):raise SystemExit('C compiler required')
    unittest.main(verbosity=2)
