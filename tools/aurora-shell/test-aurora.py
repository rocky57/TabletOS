#!/usr/bin/env python3
import os,re,runpy,subprocess,sys,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'native-patch.py'));L=runpy.run_path(str(HERE/'lab.py'));I=runpy.run_path(str(HERE/'install-native.py'))
E=runpy.run_path(str(HERE/'test-experience.py'))
REPO='--repository' in sys.argv
if REPO:sys.argv.remove('--repository')
GRID='''<interface><template class="PhoshAppGrid" parent="GtkBox"><child><object class="HdyDeck" id="deck"><child><object class="GtkBox"><property name="orientation">vertical</property><child><object class="GtkBox"><child><object class="GtkSearchEntry" id="search"><signal name="search-changed" handler="on_search_changed" object="PhoshAppGrid" swapped="no"/></object></child></object></child><child><object class="GtkScrolledWindow" id="scrolled_window"><child><object class="GtkBox"><child><object class="GtkRevealer" id="favs_revealer"><child><object class="GtkBox"><child><object class="GtkFlowBox" id="favs"/></child><child><object class="GtkSeparator"/></child></object></child></object></child><child><object class="GtkFlowBox" id="apps"/></child><child><object class="GtkToggleButton" id="btn_adaptive"/></child></object></child></object></child></object><packing><property name="name">main_grid</property></packing></child><child><object class="GtkBox"><child><object class="GtkFlowBox" id="folder_apps"/></child></object></child></object></child></template></interface>'''
BASE_BUTTON='''<interface><template class="PhoshAppGridBaseButton" parent="GtkFlowBoxChild"><child><object class="PhoshClamp"><property name="natural-size">84</property><property name="width-request">84</property><child><object class="GtkButton" id="button"><signal name="clicked" handler="on_clicked_cb"/><child><object class="GtkBox" id="box"><property name="spacing">6</property><child><object class="PhoshFadingLabel" id="label"/></child></object></child></object></child></object></child></template></interface>'''
C='''static void
phosh_app_grid_init (PhoshAppGrid *self)
{
  toggle_favorites_revealer (self);
}


static void
phosh_app_grid_dispose (GObject *object)
{
}
'''
WORK='''name: Forky
jobs:
  kernel:
    runs-on: ubuntu-24.04
    steps:
      - run: kernel-cache.py verify
  image:
    needs: kernel
    steps:
      - run: |
          python3 tools/forky/test-stability.py --repository
          python3 tools/forky/test-app-catalog.py --repository
          python3 tools/forky/slim-profile.py "$GITHUB_WORKSPACE"
          echo 0.7.21
      - name: Add performance kernel alongside Debian kernel and build image
        run: echo build
      - run: |
          test-uefi.sh
          test-split-boot.sh
          test-refind-boot.sh
          virtual-lab --require-gui
          cp "$GITHUB_WORKSPACE/tools/forky/README.md" "$RUNNER_TEMP/miix-perf-release/README-FORKY.md"
      - uses: actions/upload-artifact@v4
        with:
          name: TabletOS-Miix-Forky-v0.7.1-run${{ github.run_id }}
  publish-preview:
    needs: image
    steps:
      - run: gh release create test
'''

class Aurora(unittest.TestCase):
    def test_native_grid_structure(self):
        x=P['read_ui'](P['grid'](GRID));orig=P['read_ui'](GRID)
        self.assertEqual(P['interface_contract'](x),P['interface_contract'](orig))
        fav=P['object_id'](x,'favs_revealer');scroll=P['object_id'](x,'scrolled_window')
        self.assertNotIn(fav,list(scroll.iter()))
        main=P['parent'](x,P['parent'](x,scroll))
        self.assertIs(main,P['parent'](x,P['parent'](x,fav)))
        self.assertEqual(main.findall('child')[-1].find('object').get('id'),'favs_revealer')
        self.assertEqual(len([s for s in x.iter('object') if s.get('class')=='GtkSeparator']),0)
        self.assertIn('max-content-height',P['dump_ui'](x));self.assertIn('aurora-native-dock',P['dump_ui'](x))
    def test_native_button(self):
        x=P['read_ui'](P['base_button'](BASE_BUTTON));self.assertEqual(P['interface_contract'](x),P['interface_contract'](P['read_ui'](BASE_BUTTON)))
        self.assertIn('>96<',P['dump_ui'](x));self.assertIn('>8<',P['dump_ui'](x))
    def test_c_marker_and_guard(self):
        result=P['native_c'](C);self.assertIn(P['MARK'],result);self.assertIn('gtk_flow_box_set_max_children_per_line',result)
        with self.assertRaises(ValueError):P['native_c'](result)
    def test_patch_atomic_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);(r/'meson.build').write_text("project('phosh','c',version: '0.59.0')")
            for f,t in zip(P['FILES'],[GRID,BASE_BUTTON,C,'/* original */\n']):
                p=r/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t)
            for f,t in E['fixture']().items():
                p=r/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t)
            (r/'src/lockscreen.c').write_text('unchanged lock code')
            before=(r/P['FILES'][0]).read_bytes();(r/P['FILES'][2]).write_text('changed upstream')
            with self.assertRaises(ValueError):P['patch'](r)
            self.assertEqual((r/P['FILES'][0]).read_bytes(),before)
            (r/P['FILES'][2]).write_text(C);self.assertEqual(set(P['patch'](r)),set(P['FILES'])|set(E['E']['TRANSFORMS']))
            self.assertEqual((r/'src/lockscreen.c').read_text(),'unchanged lock code')
    def test_exact_family(self):
        raw='phosh\tinstalled\tphosh\t0.59.0-1\tamd64\nphosh-common\tinstalled\tphosh\t0.59.0-1\tall\nphoc\tinstalled\tphoc\t0.59.0-1\tamd64\n'
        packages={('phosh','amd64'):'a',('phosh-common','all'):'b',('phosh-plugins','amd64'):'c'}
        e,p=I['choose'](raw,packages);self.assertEqual(e,{'phosh':'amd64','phosh-common':'all'});self.assertEqual(p,['a','b'])
        with self.assertRaises(ValueError):I['choose'](raw.replace('0.59.0-1','0.59.1-1'),packages)
        with self.assertRaises(ValueError):I['choose'](raw,{('phosh','amd64'):'a'})
    def test_dock_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);a=r/'usr/share/applications';a.mkdir(parents=True)
            ids=['brave-browser.desktop','org.xfce.Thunar.desktop','tabletos-google-gmail.desktop','tabletos-google-drive.desktop','tabletos-youtube.desktop','tabletos-update.desktop']
            local=r/'usr/local/share/applications';local.mkdir(parents=True)
            for i in ids:((local if i.startswith('tabletos-') else a)/i).touch()
            self.assertEqual(I['dock_defaults'](r),ids)
            (a/ids[0]).unlink()
            with self.assertRaises(ValueError):I['dock_defaults'](r)
    def test_apt_plan(self):
        e={'phosh':'amd64','phosh-common':'all'};v=I['VERSION'];s=f'Inst phosh [0.59.0-1] ({v} local-deb [amd64])\nInst phosh-common [0.59.0-1] ({v} local-deb [all])'
        I['verify_plan'](s,e)
        for bad in (s+'\nRemv gnome-session',s+'\nInst other (1 local [amd64])',s.replace(v,'0.60.0'),s.splitlines()[0]):
            with self.assertRaises(ValueError):I['verify_plan'](bad,e)
    def test_workflow_no_publish(self):
        s=L['derive'](WORK);self.assertNotIn('gh release',s);self.assertNotIn('publish-preview:',s);self.assertIn('needs: [kernel, aurora-native]',s)
        self.assertIn('TabletOS-Aurora-Native-Lab-v0.8.0-dev2',s);self.assertIn('sudo --preserve-env=GITHUB_RUN_ID unshare',s)
        self.assertLess(s.index('Install native Aurora into fresh rootfs'),s.index('Add performance kernel'))
        self.assertIn('test-refind-boot.sh',s)
    def test_probe(self):
        raw="        echo TABLETOS_ICON_GATE_OK\n        printf '\\nTABLETOS_GUI_OK\\n'\n"
        s=L['probe'](raw);self.assertLess(s.index('TABLETOS_ICON_GATE_OK'),s.index('TABLETOS_AURORA_NATIVE_GATE_OK'));self.assertLess(s.index('TABLETOS_AURORA_NATIVE_GATE_OK'),s.index("printf '\\nTABLETOS_GUI_OK\\n'"))
        self.assertIn('TABLETOS_AURORA_LOCK_GATE_OK',s);self.assertIn('require-unlock',s);self.assertIn('LockedHint',s);self.assertNotIn('unlock-session',s)
        with self.assertRaises(ValueError):L['probe'](raw.replace('TABLETOS_ICON_GATE_OK','missing'))
        subprocess.run(['bash','-n'],input=s,text=True,check=True)
    def test_bash_syntax(self):
        for name in ('build-native.sh','install-native.sh'):subprocess.run(['bash','-n',str(HERE/name)],check=True)
    def test_exact_repo_workflow(self):
        if not REPO:self.skipTest('Repository checkout not available in payload-only mode')
        root=HERE.parents[1];original=root/'.github/workflows/build-miix-forky.yml';out=root/L['WORKFLOW'];self.assertEqual(out.read_text(),L['derive'](original.read_text()))
        self.assertIn("SHELL_VERSION='0.7.21'",(root/'tools/forky/slim-profile.py').read_text())
        self.assertIn('TABLETOS_ICON_GATE_OK',(root/'tools/forky/slim-profile.py').read_text())
        self.assertIn('test-app-catalog.py --repository',original.read_text())

if __name__=='__main__':unittest.main(verbosity=2)
