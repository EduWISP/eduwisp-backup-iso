#!/usr/bin/python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Motore dell'installatore di EduWISP Backup: prepara i dischi e copia il sistema.

Il sistema non è cifrato: gli archivi arrivano già cifrati dai server EduWISP e qui non ci sono
le chiavi. Gli archivi vanno su un disco a parte o nello spazio che resta del disco del sistema;
il primo avvio li prepara con il ruolo ansible-eduwisp-backup. Le risposte arrivano in JSON su
stdin; su stdout esce una riga JSON per passo. Fuori dall'immagine EduWISP si rifiuta di partire.
"""

import json
import os
import re
import subprocess
import sys
import time

import risposte as controlli

T = "/target"
SISTEMA = "/run/live/medium/eduwisp/sistema.squashfs"
INSTALLA = "/run/live/medium/eduwisp/installa"
REGISTRO = "/var/log/eduwisp-installatore.log"
STATO = "/var/lib/eduwisp-installa"
RISPOSTE = ("nome", "amministrazione", "porta", "email", "smtp", "smtp_porta", "smtp_utente", "smtp_password")


def di(percento, testo, **altro):
    print(json.dumps({"percento": percento, "testo": testo, **altro}), flush=True)


def esegui(*comando, ingresso=None):
    with open(REGISTRO, "a") as log:
        log.write("+ " + " ".join(comando) + "\n")
        log.flush()
        return subprocess.run(comando, input=ingresso, text=True, stdout=log, stderr=log, check=True)


def leggi(*comando):
    return subprocess.run(comando, capture_output=True, text=True, check=True).stdout.strip()


def scrivi(percorso, testo, modo=0o644):
    percorso = T + percorso
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    fd = os.open(percorso, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "w") as f:
        f.write(testo)
    os.chmod(percorso, modo)


def dentro(*comando, ingresso=None):
    return esegui("chroot", T, *comando, ingresso=ingresso)


def partizione(disco, n):
    return f"{disco}p{n}" if disco[-1].isdigit() else f"{disco}{n}"


def scheda_di_rete():
    """La scheda collegata; se sono più d'una, la prima in ordine di nome."""
    schede = sorted(n for n in os.listdir("/sys/class/net") if os.path.exists(f"/sys/class/net/{n}/device"))
    for n in schede:
        esegui("ip", "link", "set", n, "up")
    time.sleep(4)
    for n in schede:
        with open(f"/sys/class/net/{n}/operstate") as f:
            if f.read().strip() == "up":
                return n
    if not schede:
        raise RuntimeError("nessuna scheda di rete trovata")
    return schede[0]


def prepara_dischi(disco, archivi):
    """Sistema: BIOS, EFI, 14 GB di sistema, 2 GB di swap. Archivi: il resto del disco o un disco a parte.
    La partizione degli archivi resta vuota: il ruolo la formatta solo se non trova nulla."""
    esegui("wipefs", "-a", disco)
    esegui("sgdisk", "-Z", disco)
    stesso = not archivi
    esegui("sgdisk", "-n1:0:+1M", "-t1:ef02", "-n2:0:+512M", "-t2:ef00", "-n3:0:+14G", "-t3:8300", "-n4:0:+2G", "-t4:8200",
           *(["-n5:0:0", "-t5:8e00", "-c5:eduwisp-archivi"] if stesso else []), disco)
    if not stesso:
        esegui("wipefs", "-a", archivi)
        esegui("sgdisk", "-Z", archivi)
        esegui("sgdisk", "-n1:0:0", "-t1:8e00", "-c1:eduwisp-archivi", archivi)
        esegui("partprobe", archivi)
    esegui("partprobe", disco)
    esegui("udevadm", "settle")
    p = {k: partizione(disco, n) for k, n in (("efi", 2), ("sistema", 3), ("swap", 4))}
    p["archivi"] = partizione(disco, 5) if stesso else partizione(archivi, 1)
    for x in p.values():
        esegui("wipefs", "-a", x)
    if int(leggi("blockdev", "--getsize64", p["archivi"])) < 20 * 10**9:
        raise RuntimeError("per gli archivi restano meno di 20 GB: usa un disco più grande o un disco a parte")
    esegui("mkfs.vfat", "-F32", "-n", "EFI", p["efi"])
    esegui("mkfs.ext4", "-q", "-F", "-L", "sistema", p["sistema"])
    os.makedirs(T, exist_ok=True)
    esegui("mount", p["sistema"], T)
    os.makedirs(T + "/boot/efi", exist_ok=True)
    esegui("mount", p["efi"], T + "/boot/efi")
    return p


def copia_sistema():
    proc = subprocess.Popen(["unsquashfs", "-f", "-percentage", "-d", T, SISTEMA], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    fatto = -1
    for riga in proc.stdout:
        m = re.search(r"(\d+)\s*$", riga)
        if m and int(m[1]) <= 100 and int(m[1]) // 10 != fatto:
            fatto = int(m[1]) // 10
            di(20 + fatto * 4, "Copia del sistema")
    if proc.wait():
        raise RuntimeError("copia del sistema non riuscita")
    os.chown(T, 0, 0)
    os.chmod(T, 0o755)


def configura(r, p):
    r["scheda"] = scheda_di_rete()
    uuid = {k: leggi("blkid", "-s", "UUID", "-o", "value", p[k]) for k in ("efi", "sistema")}
    pid = {k: leggi("blkid", "-s", "PARTUUID", "-o", "value", p[k]) for k in ("swap", "archivi")}
    scrivi("/etc/crypttab", f"cswap PARTUUID={pid['swap']} /dev/urandom swap,cipher=aes-xts-plain64,size=512\n", 0o600)
    scrivi("/etc/fstab", f"UUID={uuid['sistema']} / ext4 errors=remount-ro 0 1\nUUID={uuid['efi']} /boot/efi vfat umask=0077 0 1\n"
           "/dev/mapper/cswap none swap sw 0 0\n")
    r["disco_archivi"] = f"/dev/disk/by-partuuid/{pid['archivi']}"
    nome = r["nome"].split(".")[0]
    scrivi("/etc/hostname", r["nome"] + "\n")
    scrivi("/etc/hosts", f"127.0.0.1 localhost\n{r['ip'].split('/')[0]} {r['nome']} {nome}\n::1 localhost ip6-localhost ip6-loopback\n")
    scrivi("/etc/network/interfaces", "auto lo\niface lo inet loopback\n\n"
           f"auto {r['scheda']}\niface {r['scheda']} inet static\n    address {r['ip']}\n    gateway {r['gateway']}\n")
    scrivi("/etc/resolv.conf", "".join(f"nameserver {d}\n" for d in r["dns"].split()))
    scrivi("/etc/default/keyboard", 'XKBMODEL="pc105"\nXKBLAYOUT="it"\n')
    scrivi("/etc/machine-id", "")
    scrivi("/etc/initramfs-tools/conf.d/resume", "RESUME=none\n")


def avvio_del_sistema(disco):
    for d in ("dev", "proc", "sys", "run"):
        esegui("mount", "--rbind", "/" + d, f"{T}/{d}")
        esegui("mount", "--make-rslave", f"{T}/{d}")
    dentro("ssh-keygen", "-A")
    os.makedirs(T + "/boot/grub", exist_ok=True)
    esegui("cp", "-r", T + "/usr/share/eduwisp/grub", T + "/boot/grub/eduwisp")
    scrivi("/etc/default/grub", 'GRUB_DEFAULT=0\nGRUB_TIMEOUT=3\nGRUB_DISTRIBUTOR="EduWISP Backup"\n'
           'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\nGRUB_CMDLINE_LINUX=""\nGRUB_DISABLE_OS_PROBER=true\n'
           "GRUB_GFXMODE=1024x768,auto\nGRUB_THEME=/boot/grub/eduwisp/theme.txt\n")
    dentro("update-initramfs", "-u", "-k", "all")
    dentro("grub-install", "--target=i386-pc", "--recheck", disco)
    dentro("grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--removable", "--uefi-secure-boot", "--no-nvram",
           "--bootloader-id=debian")
    dentro("update-grub")


def servizi(r):
    """Primo avvio e risposte. Le risposte (con la password della posta) le cancella il primo avvio."""
    esegui("cp", "-r", INSTALLA, T + "/opt/eduwisp-installa")
    pa = T + "/opt/eduwisp-installa/primo-avvio"
    esegui("chmod", "0755", pa + "/configura.sh")
    esegui("install", "-m", "0755", pa + "/eduwisp-backup-server", T + "/usr/local/sbin/eduwisp-backup-server")
    esegui("install", "-m", "0644", pa + "/eduwisp-primo-avvio.service", T + "/etc/systemd/system/eduwisp-primo-avvio.service")
    dentro("systemctl", "enable", "eduwisp-primo-avvio.service")
    # Pannello di gestione (ADR-0033): utente admin con la password di root, da cambiare al primo accesso.
    dentro("/usr/local/sbin/eduwisp-gestione", "utente", "iniziale", "admin", ingresso=r["root"] + "\n")
    base = STATO + "/risposte"
    os.makedirs(T + base, mode=0o700, exist_ok=True)
    os.chmod(T + STATO, 0o700)
    for k in RISPOSTE + ("disco_archivi",):
        scrivi(f"{base}/{k}", r.get(k, ""), 0o600)


def chiudi_disco():
    for d in ("run", "sys", "proc", "dev"):
        esegui("umount", "-R", "-l", f"{T}/{d}")
    esegui("umount", "-R", T)
    esegui("sync")


def installa():
    with open("/proc/cmdline") as f:
        if os.geteuid() or "eduwisp.installatore" not in f.read().split() or not os.path.exists(SISTEMA):
            di(0, "Si può usare solo dall'immagine avviabile EduWISP.")
            return 1
    os.umask(0o022)
    r = json.load(sys.stdin)
    for k in ("archivi",) + RISPOSTE:
        r.setdefault(k, "")
    for controllo in (controlli.dischi, controlli.rete, controlli.accesso, controlli.avvisi, controlli.amministratore):
        errore = controllo(r)
        if errore:
            di(0, errore)
            return 1
    try:
        di(5, "Preparazione dei dischi")
        p = prepara_dischi(r["disco"], r["archivi"])
        di(20, "Copia del sistema")
        copia_sistema()
        di(65, "Rete e nome del server")
        configura(r, p)
        di(75, "Avvio del sistema")
        avvio_del_sistema(r["disco"])
        dentro("chpasswd", ingresso=f"root:{r['root']}\n")
        di(92, "Ultimi passi")
        servizi(r)
        esegui("sync")
        chiudi_disco()
    except (subprocess.CalledProcessError, OSError, RuntimeError) as e:
        passo = " ".join(e.cmd[:3]) if isinstance(e, subprocess.CalledProcessError) else str(e)
        di(0, f"errore in: {passo}")
        return 1
    di(100, "Installazione completata")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["installa"]:
        sys.exit(installa())
    if sys.argv[1:] == ["riavvia"]:
        with open("/proc/cmdline") as f:
            if "eduwisp.installatore" in f.read().split():
                subprocess.run(["systemctl", "reboot", "--force"], check=False)
