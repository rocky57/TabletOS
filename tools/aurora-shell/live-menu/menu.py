#!/usr/bin/python3
"""Touch-friendly native upgrade button. All downloads automatic, no token."""
import json,os,shlex,shutil,subprocess,sys,threading
from pathlib import Path
HERE=Path(__file__).resolve().parent
WORKER=HERE/'worker.py'
RESULT=Path('/run/tabletos-aurora-native-result.json')
UNIT='tabletos-aurora-native-live.service'


def current_version():
    try:return subprocess.check_output(['/usr/bin/dpkg-query','-W','-f=${Version}','phosh'],text=True,timeout=3).strip()
    except (OSError,subprocess.SubprocessError):return 'nieznana'


def auth_command(mode,terminal=False,which=shutil.which):
    if mode not in ('check','install','rollback'):raise ValueError('Nieprawidlowa operacja')
    args=[str(WORKER),'--queue',mode]
    if not terminal and which('pkexec'):return [which('pkexec'),*args],False
    if which('kgx') and which('sudo'):
        # Fixed action and root-owned executable only. No shell substitution.
        return [which('kgx'),'-e',shlex.join([which('sudo'),*args])],True
    raise RuntimeError('Brak pkexec lub terminala kgx/sudo. Uzyj konsoli tekstowej.')


def status_text():
    try:
        d=json.loads(RESULT.read_text());a=d.get('action');s=d.get('status');detail=d.get('detail')
        label={'install':'Instalacja','check':'Weryfikacja','rollback':'Powrot do Phosh'}.get(a,'Aurora')
        value={'running':'w toku','success':'zakonczono poprawnie','failed-restored':'nieudana; przywrocono Phosh','failed':'nieudana'}.get(s,'nieznany stan')
        extra={'queued':'Oczekiwanie na usluge systemowa.','checking-release':'Sprawdzam oficjalny build i jego sumy kontrolne.','verification-and-backup':'Sprawdzam pakiety, zgodnosc i przygotowuje kopie Phosh.','package-transaction':'Zmiana powloki. Nie wylaczaj tabletu.','console-recovery-required':'Potrzebna konsola tekstowa i odzyskanie pakietow.','verification-failed':'Sprawdz log. Pakiety nie zostaly zmienione.','session-restart-requested':'Zlecono ponowne uruchomienie pulpitu.','queue-failed':'Nie udalo sie uruchomic uslugi.','already-current':'Aurora dev2 jest juz zainstalowana.','already-restored':'Oryginalny Phosh jest juz zainstalowany.'}.get(detail,'')
        fraction=0.0
        if detail=='downloading' and type(d.get('downloaded')) is int and type(d.get('total')) is int and 0<=d['downloaded']<=d['total'] and d['total']>0:
            fraction=d['downloaded']/d['total'];extra=f"Pobieranie: {d['downloaded']/1048576:.1f} / {d['total']/1048576:.1f} MiB ({fraction*100:.0f}%)"
        if s=='success':fraction=1.0
        busy=s=='running'
        if busy:
            # A killed worker must not leave the menu permanently disabled.
            q=subprocess.run(['/usr/bin/systemctl','is-active','--quiet',UNIT],timeout=3)
            if q.returncode in (3,4) and detail!='queued':busy=False;extra='Usluga nie dziala. Sprawdz log przed ponowna operacja.'
        return label+': '+value+'. '+extra,busy,fraction
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):return 'Gotowe. Pobieranie i sprawdzanie ZIP odbywa sie automatycznie.',False,0.0


def main():
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk,GLib
    if os.geteuid()==0:raise SystemExit('Run menu as normal desktop user')
    w=Gtk.Window(title='Aurora 0.8 - aktualizacja bez Wipe');w.set_default_size(520,510);w.connect('destroy',Gtk.main_quit)
    scroll=Gtk.ScrolledWindow();w.add(scroll)
    box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin=18);scroll.add(box)
    heading=Gtk.Label(label='Aurora Native 0.8.0-dev2',xalign=0);box.pack_start(heading,False,False,0)
    version=Gtk.Label(label='Obecna powloka: '+current_version(),xalign=0,wrap=True);box.pack_start(version,False,False,0)
    intro=Gtk.Label(label='Pobiera automatycznie sprawdzony ZIP z GitHub Releases. Zachowuje aplikacje, dane, kernel i EFI. Instalacja zamknie sesje graficzna. Zapisz otwarte dokumenty. Powrot do Phosh z lokalnej kopii bez internetu.',xalign=0,wrap=True);box.pack_start(intro,False,False,0)
    status=Gtk.Label(label='',xalign=0,wrap=True,selectable=True);box.pack_start(status,False,False,0)
    progress=Gtk.ProgressBar();progress.set_show_text(True);box.pack_start(progress,False,False,0)
    terminal_auth=Gtk.CheckButton(label='Potwierdz haslo administratora w terminalu');box.pack_start(terminal_auth,False,False,0)
    buttons={};pending=[False];local_message=[None];seen=[None]
    def update():
        msg,busy,fraction=status_text()
        try:stamp=RESULT.stat().st_mtime_ns
        except OSError:stamp=None
        if stamp!=seen[0]:seen[0]=stamp;local_message[0]=None
        if not pending[0]:status.set_text(local_message[0] or msg)
        progress.set_fraction(fraction);progress.set_text(f'{fraction*100:.0f}%' if fraction>0 else '')
        for action,b in buttons.items():b.set_sensitive(not pending[0] and not busy)
        return True
    def launch(_button,mode):
        if mode!='check':
            d=Gtk.MessageDialog(transient_for=w,modal=True,message_type=Gtk.MessageType.WARNING,buttons=Gtk.ButtonsType.OK_CANCEL,text='Pobrac i zainstalowac Aurore?' if mode=='install' else 'Przywrocic oryginalny Phosh?')
            d.format_secondary_text('Sesja graficzna zostanie zamknieta dopiero po weryfikacji i przygotowaniu kopii. Operacja jest wykonywana poza pulpitem. Nie wylaczaj urzadzenia. Potwierdzisz uprawnienia administratora.')
            answer=d.run();d.destroy()
            if answer!=Gtk.ResponseType.OK:return
        pending[0]=True;local_message[0]=None;status.set_text('Oczekiwanie na autoryzacje administratora...');update()
        terminal=terminal_auth.get_active()
        def task():
            try:
                args,is_terminal=auth_command(mode,terminal)
                if is_terminal:
                    subprocess.Popen(args);message='Potwierdz haslo w otwartym terminalu. Po autoryzacji operacja przejdzie do uslugi systemowej.'
                else:
                    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
                    message='Zlecono operacje. Status pojawi sie ponizej.' if p.returncode==0 else 'Nie uruchomiono operacji: '+p.stdout[-1400:]
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:message=str(error)
            def done():
                pending[0]=False;local_message[0]=message
                status.set_text(message);update();return False
            GLib.idle_add(done)
        threading.Thread(target=task,daemon=True).start()
    for mode,label in [('install','Pobierz i zainstaluj Aurora 0.8'),('check','Pobierz i sprawdz (bez instalacji)'),('rollback','Przywroc oryginalny Phosh')]:
        b=Gtk.Button(label=label);b.set_size_request(-1,52);b.connect('clicked',launch,mode);box.pack_start(b,False,False,0);buttons[mode]=b
    def logs(_):
        try:data=subprocess.check_output(['/usr/bin/journalctl','-u',UNIT,'-n','80','--no-pager'],stderr=subprocess.STDOUT,text=True,timeout=5)
        except (OSError,subprocess.SubprocessError):data='Dziennik moze wymagac sudo z konsoli. sudo journalctl -u '+UNIT+' -n 100 --no-pager'
        d=Gtk.MessageDialog(transient_for=w,modal=True,message_type=Gtk.MessageType.INFO,buttons=Gtk.ButtonsType.CLOSE,text='Log operacji');d.format_secondary_text(data[-5000:]);d.run();d.destroy()
    log=Gtk.Button(label='Pokaz ostatni log');log.connect('clicked',logs);box.pack_start(log,False,False,0)
    GLib.timeout_add_seconds(2,update);w.show_all();update();Gtk.main()

if __name__=='__main__':main()
