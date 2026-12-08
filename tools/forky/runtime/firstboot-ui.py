#!/usr/bin/python3
"""Unprivileged first-boot GTK wizard; password goes through stdin only."""
import os
from pathlib import Path
import subprocess
import threading
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, GLib
PENDING=Path('/var/lib/tabletos/firstboot-pending')


def lab():
    try:
        return (subprocess.run(['/usr/bin/systemd-detect-virt','--vm','--quiet'],timeout=3).returncode==0
                and Path('/sys/class/dmi/id/product_name').read_text().strip()=='TabletOS Virtual Lab')
    except (OSError,subprocess.SubprocessError): return False


def main():
    if os.geteuid()==0 or not PENDING.is_file() or lab(): return
    app=Gtk.Application(application_id='org.tabletos.FirstBoot')
    def activate(app):
        if app.get_active_window(): app.get_active_window().present(); return
        if not PENDING.is_file(): app.quit(); return
        w=Gtk.ApplicationWindow(application=app,title='TabletOS - Pierwsze uruchomienie')
        w.set_default_size(420,420);w.set_border_width(14)
        # Session-scoped inhibitor, released when wizard closes. No permanent lock changes.
        cookie=app.inhibit(w,Gtk.ApplicationInhibitFlags.IDLE,'Ustawianie pierwszego hasla')
        def release(*_):
            if cookie: app.uninhibit(cookie)
        w.connect('destroy',release)
        scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        b=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin=10)
        b.pack_start(Gtk.Image.new_from_icon_name('changes-prevent-symbolic',Gtk.IconSize.DIALOG),False,False,0)
        title=Gtk.Label(label='Zabezpiecz swoj tablet');title.get_style_context().add_class('title')
        b.pack_start(title,False,False,0)
        b.pack_start(Gtk.Label(label='Haslo do odblokowania i zarzadzania systemem. Minimum 8 znakow lub 6 cyfr.',wrap=True),False,False,0)
        fields=[]
        for name in ('Nowe haslo','Powtorz haslo'):
            entry=Gtk.Entry();entry.set_visibility(False);entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            entry.set_placeholder_text(name);entry.set_max_length(256);entry.set_size_request(-1,46)
            b.pack_start(entry,False,False,0);fields.append(entry)
        reveal=Gtk.CheckButton(label='Pokaz haslo');reveal.connect('toggled',lambda q:[e.set_visibility(q.get_active()) for e in fields]);b.pack_start(reveal,False,False,0)
        status=Gtk.Label(wrap=True);b.pack_start(status,False,False,0)
        save=Gtk.Button(label='Ustaw haslo i kontynuuj');save.set_size_request(-1,48);save.get_style_context().add_class('suggested-action');b.pack_start(save,False,False,0)
        logs=Gtk.Button(label='Zbierz logi');logs.connect('clicked',lambda *_:subprocess.Popen(['/usr/local/bin/tabletos-support']));b.pack_start(logs,False,False,0)
        busy=[False];alive=[True]
        w.connect('destroy',lambda *_:alive.__setitem__(0,False))
        def finished(ok):
            if not alive[0]:return False
            busy[0]=False
            if ok:
                status.set_text('Haslo ustawione.');save.set_sensitive(False)
                GLib.timeout_add(500,lambda:(w.destroy(),False)[1])
            else:
                status.set_text('Nie udalo sie zapisac hasla. Sprobuj ponownie lub zbierz logi.');save.set_sensitive(True)
            return False
        def submit(*_):
            if busy[0]:return
            value=fields[0].get_text()
            if value!=fields[1].get_text() or not ((value.isascii() and value.isdigit() and len(value)>=6) or len(value)>=8):
                status.set_text('Hasla musza byc identyczne: minimum 8 znakow lub 6 cyfr.');return
            busy[0]=True;save.set_sensitive(False);status.set_text('Zapisywanie...')
            for field in fields:field.set_text('')
            def worker(secret):
                try:
                    p=subprocess.run(['/usr/bin/sudo','-n','/usr/local/sbin/tabletos-firstboot'],input=secret.encode('utf-8'),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90)
                    ok=p.returncode==0 and not PENDING.exists()
                except (OSError,subprocess.SubprocessError):ok=False
                GLib.idle_add(finished,ok)
            threading.Thread(target=worker,args=(value,),daemon=True).start()
        save.connect('clicked',submit);fields[1].connect('activate',submit)
        def delete(*_):
            if PENDING.exists(): status.set_text('Dokoncz konfiguracje lub skorzystaj z awaryjnej konsoli.');return True
            return False
        w.connect('delete-event',delete)
        scroll.add(b);w.add(scroll);w.show_all();w.present();fields[0].grab_focus()
    app.connect('activate',activate);app.run([])

if __name__=='__main__':main()
