#!/usr/bin/env python3
import pathlib,unittest,importlib.util
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parent
LOCAL=(HERE/'player-block.py').is_file()
PERF=ROOT/'devices/lenovo-miix-300-10iby/performance'
S=(HERE/'player-block.py' if LOCAL else PERF/'modern-ui.py').read_text()
a=S.index('# BEGIN TABLETOS_AURORATUBE_AV_V1');b=S.index('# END TABLETOS_AURORATUBE_AV_V1')
NS={};exec(compile(S[a:b],'player','exec'),NS)

def args(quality=720,decoder='copy',audio='auto',video='2Vv-BfVoq4g'):
    return NS['modern_tube_player_args']('/usr/bin/mpv','/usr/bin/yt-dlp','/usr/bin/qjs',video,quality,decoder,audio)

class Playback(unittest.TestCase):
    def test_default_copy_stereo(self):
        a=args()
        for opt in ('--hwdec=vaapi-copy','--hwdec-codecs=h264','--vo=gpu','--gpu-api=opengl','--aid=auto','--mute=no','--audio-channels=stereo','--audio-fallback-to-null=no','--no-config'):
            self.assertIn(opt,a)
        self.assertFalse(any(x.startswith('--ao=') for x in a))
        self.assertEqual(a[-2:],[ '--','https://www.youtube.com/watch?v=2Vv-BfVoq4g'])
    def test_software_cap_and_auto(self):
        a=args(720,'software');self.assertIn('--hwdec=no',a)
        fmt=next(x for x in a if x.startswith('--ytdl-format='));self.assertNotIn('720',fmt);self.assertIn('480',fmt)
        self.assertIn('--hwdec=auto-safe',args(720,'auto'))
    def test_audio_modes(self):
        for driver in ('pipewire','pulse','alsa'):
            a=args(audio=driver);self.assertEqual([x for x in a if x.startswith('--ao=')],['--ao='+driver])
    def test_all_formats_have_audio(self):
        for q in (480,720):
            for fmt in NS['modern_tube_format'](q).split('/'):
                self.assertTrue(('+ba' in fmt and fmt.startswith('bv')) or (fmt.startswith('b[') and 'acodec' in fmt),fmt)
                self.assertIn('height<=',fmt)
    def test_invalid_args(self):
        for kw in ({'quality':1080},{'decoder':'vulkan'},{'audio':'null'},{'video':'--bad'}):
            with self.assertRaises(ValueError):args(**kw)
        with self.assertRaises(ValueError):NS['modern_tube_player_args']('mpv','bad,path','qjs','2Vv-BfVoq4g')
    @unittest.skipIf(LOCAL,'Repository composition runs in Termux/CI')
    def test_repository_composition(self):
        def load(name,p):
            spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
        prep=load('stable_prepare',PERF/'prepare-ci.py');src=prep.modern_launcher((ROOT/'common/tablet-shell/tabletos-launcher').read_text())
        overlay=load('forky_reliability',ROOT/'tools/forky/reliability.py');forky=overlay.launcher_overlay(src)
        for s in (src,forky):
            compile(s,'launcher','exec')
            self.assertEqual(s.count('# BEGIN TABLETOS_AURORATUBE_AV_V1'),1)
            self.assertIn('modern_tube_player_args(mpv,tool,qjs,video,chosen,mode,ao)',s)
            self.assertIn('TABLETOS_NATIVE_GESTURES_V1',s)
            self.assertIn('modern_tube_dialog(None)',s)
        for name in ('build-ota.yml','build-forky-ota.yml'):
            self.assertIn('python3 tests/test-auroratube-av.py',(ROOT/'.github/workflows'/name).read_text())

if __name__=='__main__':unittest.main(verbosity=2)
