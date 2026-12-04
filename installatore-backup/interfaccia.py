#!/usr/bin/python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Installatore grafico di EduWISP Backup: fa le domande e passa le risposte al motore."""

import json
import os
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

import risposte as controlli  # noqa: E402

QUI = os.path.dirname(os.path.abspath(__file__))
MOTORE = os.environ.get("EDUWISP_MOTORE", os.path.join(QUI, "motore.py"))
SEGRETI = ("root", "root2", "smtp_password")

CSS = b"""
window { background: #f8fafc; color: #0f172a; font-size: 12pt; }
.lato { background: #0f172a; padding: 28px 24px; }
.lato label { color: #94a3b8; padding: 7px 0; }
.lato .qui { color: #ffffff; font-weight: bold; }
.lato .marca { color: #ffffff; font-size: 20pt; font-weight: bold; }
.titolo { font-size: 20pt; font-weight: bold; }
.spiega { color: #475569; }
.errore { color: #b91c1c; font-weight: bold; }
.avviso { background: #fef3c7; color: #78350f; padding: 12px; border-radius: 8px; }
.fatto { background: #dcfce7; color: #14532d; padding: 12px; border-radius: 8px; }
entry { min-height: 36px; }
button { min-height: 38px; padding: 0 22px; }
button.avanti { background: #1d4ed8; color: #ffffff; border: none; text-shadow: none; }
button.avanti:disabled { background: #94a3b8; }
"""


def etichetta(testo, classe=None):
    e = Gtk.Label(label=testo, xalign=0, wrap=True, max_width_chars=68)
    if classe:
        e.get_style_context().add_class(classe)
    return e


def dischi():
    """Dischi interi scrivibili da almeno 20 GB, senza quello da cui si avvia l'installatore."""
    d = json.loads(subprocess.run(
        ["lsblk", "-bdJo", "PATH,SIZE,MODEL,TYPE,RO,FSTYPE,LABEL"], capture_output=True, text=True, check=True).stdout)
    return [x for x in d["blockdevices"] if x["type"] == "disk" and not x["ro"] and int(x["size"]) >= 20 * 10**9
            and x["label"] != "EDUWISP_BACKUP" and not x["path"].startswith(("/dev/zram", "/dev/loop"))]


def descrivi(d):
    return f"{d['path']}   {int(d['size']) / 10**9:.0f} GB   {(d['model'] or '').strip()}"


class Installatore(Gtk.Window):
    PASSI = ["Benvenuto", "Dischi", "Rete", "Server", "Avvisi", "Password di root", "Riepilogo", "Installazione", "Fatto"]

    def __init__(self):
        super().__init__(title="EduWISP")
        self.r = {}
        self.campi = {}
        self.passo = 0
        tutto = Gtk.Box()
        lato = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lato.get_style_context().add_class("lato")
        segno = GdkPixbuf.Pixbuf.new_from_file_at_scale(os.path.join(QUI, "eduwisp-mark.svg"), 84, 84, True)
        lato.pack_start(Gtk.Image(pixbuf=segno, halign=Gtk.Align.START), False, False, 0)
        lato.pack_start(etichetta("EduWISP", "marca"), False, False, 0)
        lato.pack_start(etichetta("Backup · alpha"), False, False, 0)
        self.voci = [etichetta(p) for p in self.PASSI]
        for i, v in enumerate(self.voci):
            lato.pack_start(v, False, False, 10 if i == 0 else 0)
        tutto.pack_start(lato, False, False, 0)
        destra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=32)
        self.pagine = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        rotella = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rotella.add(self.pagine)
        destra.pack_start(rotella, True, True, 0)
        self.errore = etichetta("", "errore")
        destra.pack_start(self.errore, False, False, 0)
        pulsanti = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        self.indietro = Gtk.Button(label="Indietro")
        self.avanti = Gtk.Button(label="Avanti", can_default=True)
        self.avanti.get_style_context().add_class("avanti")
        self.indietro.connect("clicked", lambda _: self.vai(self.passo - 1))
        self.avanti.connect("clicked", self.prosegui)
        pulsanti.add(self.indietro)
        pulsanti.add(self.avanti)
        destra.pack_start(pulsanti, False, False, 0)
        tutto.pack_start(destra, True, True, 0)
        self.add(tutto)
        self.set_default(self.avanti)
        for i, crea in enumerate([self.benvenuto, self.dischi, self.rete, self.server, self.avvisi,
                                  self.amministratore, self.riepilogo, self.installazione, self.fatto]):
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            b.pack_start(etichetta(self.PASSI[i], "titolo"), False, False, 0)
            crea(b)
            self.pagine.add_named(b, str(i))
        self.connect("delete-event", lambda *_: True)

    # --- pagine ---------------------------------------------------------------------------
    def campo(self, b, nome, testo, valore="", aiuto="", segreto=False):
        b.pack_start(etichetta(testo), False, False, 0)
        e = Gtk.Entry(text=valore, visibility=not segreto, activates_default=True, hexpand=True)
        b.pack_start(e, False, False, 0)
        if aiuto:
            b.pack_start(etichetta(aiuto, "spiega"), False, False, 0)
        self.campi[nome] = e
        return e

    def benvenuto(self, b):
        b.add(etichetta("Questo programma installa il server di backup di EduWISP: riceve gli archivi cifrati dei server "
                        "EduWISP (scuola o family) e non ha le chiavi per leggerli."))
        b.add(etichetta("Ti servono: un indirizzo IP libero nella rete interna e la connessione a Internet."))
        b.add(etichetta("Il server di backup non va mai esposto a Internet: lo raggiungono solo la rete di amministrazione "
                        "e i server EduWISP autorizzati.", "avviso"))
        b.add(etichetta("Versione alpha: usa solo dati di esempio.", "spiega"))

    def dischi(self, b):
        b.add(etichetta("Disco del sistema (viene cancellato):"))
        self.elenco = dischi()
        self.scelte = []
        gruppo = None
        for d in self.elenco:
            gruppo = Gtk.RadioButton.new_with_label_from_widget(gruppo, descrivi(d))
            self.scelte.append((gruppo, d["path"]))
            b.add(gruppo)
        if not self.scelte:
            b.add(etichetta("Nessun disco adatto: servono almeno 20 GB.", "errore"))
        b.add(etichetta("Dove vanno gli archivi?"))
        self.scelte_archivi = []
        gruppo = Gtk.RadioButton.new_with_label(None, "Sullo stesso disco, nello spazio che resta (minimo 20 GB)")
        self.scelte_archivi.append((gruppo, ""))
        b.add(gruppo)
        # Con un solo disco non c'è un disco a parte da proporre; con più dischi il controllo esclude quello del sistema.
        for d in self.elenco if len(self.elenco) > 1 else []:
            gruppo = Gtk.RadioButton.new_with_label_from_widget(gruppo, "Su un disco a parte: " + descrivi(d))
            self.scelte_archivi.append((gruppo, d["path"]))
            b.add(gruppo)
        b.add(etichetta("Basta un solo disco. Se scegli un disco a parte, anche quello viene cancellato. Su un computer usa almeno un RAID 1.", "spiega"))
        b.add(etichetta("Importante: metti questo server su un'altra macchina o un altro storage rispetto ai server di cui salva i dati. "
                        "Se stanno sugli stessi dischi fisici, un guasto li perde tutti insieme.", "avviso"))

    def rete(self, b):
        b.add(etichetta("La rete si imposta a mano: un server deve avere sempre lo stesso indirizzo.", "spiega"))
        self.campo(b, "ip", "Indirizzo IP con la maschera", aiuto="Per esempio 192.168.1.30/24")
        self.campo(b, "gateway", "Gateway", aiuto="Per esempio 192.168.1.1")
        self.campo(b, "dns", "Server DNS", "9.9.9.9 1.1.1.1")

    def server(self, b):
        self.campo(b, "nome", "Nome del server", aiuto="Per esempio backup.example.org")
        self.campo(b, "amministrazione", "Rete di amministrazione", aiuto="Solo da qui si entra in SSH come root e nel pannello di gestione")
        self.campo(b, "porta", "Porta SSH", "22", aiuto="La usano anche i server EduWISP per mandare i backup")
        b.add(etichetta("Dopo l'installazione entra dal tuo PC con ssh root@IP e la password di root che scegli più avanti. "
                        "Uno script ti farà cambiare la password e mettere la tua chiave SSH, poi spegnerà l'accesso con password. "
                        "Hai 24 ore; dopo si riapre solo dalla console.", "avviso"))

    def avvisi(self, b):
        b.add(etichetta("Facoltativo. Il server manda un'email se un backup non arriva, se il disco si riempie o se un servizio si ferma, "
                        "più un riepilogo ogni mattina. Senza email non arriva nessun avviso: dovrai controllare tu il pannello di gestione.", "spiega"))
        self.campo(b, "email", "Email a cui mandare gli avvisi")
        self.campo(b, "smtp", "Server di posta in uscita", aiuto="Per esempio mail.example.org")
        self.campo(b, "smtp_porta", "Porta", "587")
        self.campo(b, "smtp_utente", "Utente del server di posta")
        self.campo(b, "smtp_password", "Password del server di posta", segreto=True)

    def amministratore(self, b):
        self.campo(b, "root", "Password di root, per il primo accesso (almeno 12 caratteri)", segreto=True)
        self.campo(b, "root2", "Ripeti la password di root", segreto=True)
        mostra = Gtk.CheckButton(label="Mostra le password")
        mostra.connect("toggled", lambda c: [self.campi[k].set_visibility(c.get_active()) for k in ("root", "root2")])
        b.add(mostra)
        self.mostra_password = mostra
        b.add(etichetta("La stessa password vale per il primo accesso al pannello di gestione (utente admin): "
                        "lì ti verrà chiesto di cambiarla e di collegare un'app di autenticazione.", "spiega"))

    def riepilogo(self, b):
        self.testo_riepilogo = etichetta("")
        b.add(self.testo_riepilogo)
        self.conferma = Gtk.CheckButton(label="Ho capito: il contenuto dei dischi indicati verrà cancellato per sempre")
        self.conferma.connect("toggled", lambda c: self.avanti.set_sensitive(c.get_active()))
        b.add(self.conferma)

    def installazione(self, b):
        self.barra = Gtk.ProgressBar(show_text=True, margin_top=20)
        b.add(self.barra)
        self.stato = etichetta("Preparazione…", "spiega")
        b.add(self.stato)

    def fatto(self, b):
        b.add(etichetta("Installazione completata. Togli la ISO e riavvia: il primo avvio configura tutto da solo in circa 5 minuti.", "fatto"))
        self.dopo = etichetta("", "spiega")
        b.add(self.dopo)

    # --- navigazione ----------------------------------------------------------------------
    def vai(self, passo):
        self.passo = passo
        for i, v in enumerate(self.voci):
            (v.get_style_context().add_class if i == passo else v.get_style_context().remove_class)("qui")
        self.errore.set_text("")
        self.indietro.set_visible(0 < passo < 7)
        self.avanti.set_visible(passo != 7)
        if passo != 7:
            self.set_default(self.avanti)
        self.avanti.set_sensitive(passo != 6)
        self.avanti.set_label({6: "Cancella e installa", 8: "Riavvia"}.get(passo, "Avanti"))
        if passo == 3 and not self.campi["amministrazione"].get_text():
            self.campi["amministrazione"].set_text(controlli.rete_di(self.r["ip"]))
        if passo != 5:
            self.mostra_password.set_active(False)
        if passo == 6:
            self.conferma.set_active(False)
            archivi = self.r["archivi"] or self.r["disco"] + " (spazio che resta)"
            avvisi = f"a {self.r['email']} tramite {self.r['smtp']}" if self.r["email"] else "nessuno (controlla tu il pannello)"
            self.testo_riepilogo.set_text(
                f"Disco del sistema da cancellare: {self.r['disco']}\nArchivi: {archivi}\n\n"
                f"Indirizzo: {self.r['ip']}   Gateway: {self.r['gateway']}\nDNS: {self.r['dns']}\n\n"
                f"Nome: {self.r['nome']}\nSSH: porta {self.r['porta']}, root solo da {self.r['amministrazione']}\n"
                f"Pannello di gestione: https://{self.r['ip'].split('/')[0]}:9443, solo da {self.r['amministrazione']}\n\n"
                f"Avvisi: {avvisi}\n")
        self.pagine.set_visible_child_name(str(passo))
        primo = {2: "ip", 3: "nome", 4: "email", 5: "root"}.get(passo)
        (self.campi[primo] if primo else self.conferma if passo == 6 else self.avanti).grab_focus()

    def leggi(self):
        self.r.update({k: (e.get_text() if k in SEGRETI else e.get_text().strip()) for k, e in self.campi.items()})
        self.r["disco"] = next((p for g, p in self.scelte if g.get_active()), "")
        self.r["archivi"] = next((p for g, p in self.scelte_archivi if g.get_active()), "")

    def prosegui(self, _):
        self.leggi()
        if self.passo == 8:
            subprocess.run([MOTORE, "riavvia"], check=False)
            return
        controllo = {1: controlli.dischi, 2: controlli.rete, 3: controlli.accesso, 4: controlli.avvisi,
                     5: controlli.amministratore}.get(self.passo)
        errore = controllo(self.r) if controllo else ""
        if errore:
            self.errore.set_text(errore)
            return
        self.vai(self.passo + 1)
        if self.passo == 7:
            threading.Thread(target=self.lavora, daemon=True).start()

    def lavora(self):
        """Le risposte passano al motore su stdin: mai sulla riga di comando."""
        p = subprocess.Popen([MOTORE, "installa"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        p.stdin.write(json.dumps(self.r))
        p.stdin.close()
        ultimo = {}
        for riga in p.stdout:
            try:
                ultimo = json.loads(riga)
            except ValueError:
                continue
            GLib.idle_add(self.progresso, ultimo)
        GLib.idle_add(self.finito, p.wait(), ultimo)

    def progresso(self, m):
        self.barra.set_fraction(m.get("percento", 0) / 100)
        self.barra.set_text(f"{m.get('percento', 0)}%")
        self.stato.set_text(m.get("testo", ""))

    def finito(self, esito, ultimo):
        if esito or ultimo.get("percento") != 100:
            self.errore.set_text("Installazione non riuscita: " + ultimo.get("testo", "errore sconosciuto") + "  Registro: /var/log/eduwisp-installatore.log")
            return
        ip = self.r["ip"].split("/")[0]
        self.dopo.set_text(f"Primo accesso, entro 24 ore e dalla rete di amministrazione:  ssh -p {self.r['porta']} root@{ip}\n\n"
                           f"Pannello di gestione: https://{ip}:9443 , utente admin con la password di root scelta qui.\n\n"
                           "Per autorizzare un server EduWISP a mandare i backup, dopo il primo accesso:\n"
                           "  eduwisp-backup-server aggiungi NOME IP 'CHIAVE PUBBLICA'")
        for k in SEGRETI:
            self.campi[k].set_text("")
            self.r[k] = ""
        self.vai(8)


def main():
    stile = Gtk.CssProvider()
    stile.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), stile, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    f = Installatore()
    s = Gdk.Screen.get_default()
    f.set_default_size(s.get_width(), s.get_height())
    f.set_decorated(False)
    f.show_all()
    f.fullscreen()
    f.vai(0)
    Gtk.main()


if __name__ == "__main__":
    main()
