<p align="center"><img src="https://raw.githubusercontent.com/EduWISP/.github/main/branding/eduwisp-mark.svg" alt="EduWISP" height="72"></p>

# eduwisp-backup-iso

> ⚠️ **Deprecato / Deprecated.** Il Backup è ora un **componente della ISO unica [eduwisp-iso](https://github.com/EduWISP/eduwisp-iso)**: all'installazione scegli «Backup». Questo repository non è più mantenuto. / *Backup is now a component of the unified ISO [eduwisp-iso](https://github.com/EduWISP/eduwisp-iso); this repo is no longer maintained.*

**ISO di installazione di EduWISP Backup** · *Backup server installation ISO*

Immagine avviabile con un installatore grafico guidato: installa su Debian 13 il server che riceve i backup dei server EduWISP (scuola o family), con il ruolo [`ansible-eduwisp-backup`](https://github.com/EduWISP/ansible-eduwisp-backup) ([ADR-0017](https://eduwisp.org/docs/decisioni/0017-server-di-backup/)).

> 🧪 **Versione beta, non per la produzione.** Solo dati di esempio.

🇬🇧 *Bootable image with a guided graphical installer for the EduWISP backup server on Debian 13: append-only BorgBackup archives, already encrypted by the EduWISP servers, never exposed to the Internet. **Beta, not for production.** The installer is in Italian for now.*

## Installare / Install

Requisiti: PC o VM a 64 bit, 2 CPU, 2 GB di RAM, Internet durante l'installazione. **Un solo disco** basta (sistema e archivi, almeno 40 GB); un disco a parte per gli archivi è facoltativo. BIOS o UEFI, anche con **Secure Boot** attivo.

> ⚠️ Metti il server di backup su **un'altra macchina o un altro storage** rispetto ai server di cui salva i dati: se stanno sugli stessi dischi fisici, un guasto li perde tutti insieme. Non va mai esposto a Internet.

1. Scarica la ISO e il file `.asc` dalle [release](https://github.com/EduWISP/eduwisp-backup-iso/releases) e verifica la **firma di EduWISP**:
   ```bash
   gpg --import chiave-rilasci.asc      # da questo repository
   gpg --verify eduwisp-backup-*.iso.asc eduwisp-backup-*.iso
   ```
   Impronta della chiave: `4581 2A28 3534 41A7 D49E  637B E7FE 0850 F550 CB95`.
2. Avvia dalla ISO e rispondi: dischi, rete (a mano), nome, rete di amministrazione e porta SSH, avvisi via email (facoltativi, ma senza email nessuno ti avvisa se un backup non arriva), password di root.
3. Togli la ISO e riavvia. Il primo avvio configura tutto da solo in circa 5 minuti.
4. **Primo accesso** entro 24 ore, dalla rete di amministrazione: `ssh -p PORTA root@IP`. Uno script obbligatorio fa cambiare la password, aggiungere e provare la chiave SSH, poi spegne l'accesso con password.
5. **Pannello di gestione** ([ADR-0033](https://github.com/EduWISP/docs/blob/main/docs/decisioni/0033-pannello-web-di-gestione.md)): `https://IP:9443`, solo dalla rete di amministrazione. Utente `admin` con la password di root dell'installatore; al primo accesso si cambia e si collega un'app di autenticazione (TOTP).

## Autorizzare un server EduWISP / Authorise an EduWISP server

Sul server EduWISP il ruolo `ansible-eduwisp` crea `/root/.ssh/eduwisp_backup.pub`. Qui, come root:

```bash
eduwisp-backup-server aggiungi family.example.org 192.168.1.29 'ssh-ed25519 AAAA... eduwisp-backup@family.example.org'
eduwisp-backup-server elenco
eduwisp-backup-server togli family.example.org     # la chiave non vale più, l'archivio resta
```

Il comando stampa il valore di `eduwisp_backup_repo` da usare sul server EduWISP. Ogni chiave può solo aggiungere dati al proprio archivio (`borg serve --append-only`), solo dal proprio indirizzo, con una quota. Gli archivi sono cifrati dai server: qui non ci sono le chiavi per leggerli. **Esporta subito chiave e passphrase** di ogni archivio e conservale fuori da entrambi i server.

## Costruire / Build

```bash
sudo apt install mmdebstrap squashfs-tools grub-pc-bin grub-common xorriso mtools dosfstools git
git clone https://github.com/EduWISP/ansible-eduwisp-backup
git clone https://github.com/EduWISP/eduwisp-family-iso
sudo ./build.sh ansible-eduwisp-backup "$(cat ROLE)" eduwisp-family-iso "$(cat COMMON)"
```

`ROLE` fissa il commit del ruolo. `COMMON` fissa il commit di [`eduwisp-family-iso`](https://github.com/EduWISP/eduwisp-family-iso) da cui arrivano le parti comuni: pannello di gestione, comodità di amministrazione, primo accesso SSH, logo e tema di avvio. Così il codice di sicurezza non è copiato in due posti.

## Com'è fatta / Layout

| Percorso | Contenuto |
|---|---|
| `eduwisp-backup-installer/interface.py` | Schermate (GTK 3) |
| `eduwisp-backup-installer/answers.py` | Controllo delle risposte, con test |
| `eduwisp-backup-installer/engine.py` | Partizioni, copia del sistema, avvio. Si rifiuta di partire fuori dalla ISO |
| `first-boot/` | Applica il ruolo, distrugge le risposte, prepara primo accesso e pannello; `eduwisp-backup-server` per i server autorizzati |
| `branding/grub/` | Menu di avvio |

## Licenza / License

**AGPL-3.0-or-later**, con termini aggiuntivi (sezione 7): vedi [LICENSE](LICENSE) e [NOTICE.md](NOTICE.md). I contributi richiedono il DCO (`git commit -s`).
