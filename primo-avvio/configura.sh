#!/bin/bash
# Primo avvio: configura il server di backup con le risposte date nell'installatore, senza altre domande.
set -euo pipefail
BASE=/opt/eduwisp-installa
STATO=/var/lib/eduwisp-installa
R=$STATO/risposte
REGISTRO=/var/lib/eduwisp-installa/registro.log
VARIABILI=/etc/eduwisp-backup/variabili.json
umask 077
leggi() { cat "$R/$1" 2>/dev/null || true; }

dmesg -n 1 || true
kill -s SIGRTMIN+21 1 || true
clear 2>/dev/null || true
echo "EduWISP Backup, versione alpha: configurazione in corso (circa 5 minuti)."
echo "Registro: $REGISTRO"

for _ in $(seq 1 30); do curl -fsS --max-time 5 -o /dev/null https://deb.debian.org && break; sleep 4; done

# Porta SSH scelta nell'installatore: il ruolo apre solo quella nel firewall.
PORTA=$(leggi porta)
if [ -n "$PORTA" ] && [ "$PORTA" != 22 ]; then
  echo "Port $PORTA" > /etc/ssh/sshd_config.d/05-eduwisp-porta.conf
  chmod 0644 /etc/ssh/sshd_config.d/05-eduwisp-porta.conf
  sshd -t && systemctl restart ssh
fi
NOME=$(leggi nome)
AMMINISTRAZIONE=$(leggi amministrazione)  # serve anche dopo, quando le risposte sono già cancellate

# Configurazione del ruolo: resta sul server (solo root) per poter aggiungere i server autorizzati.
mkdir -p /etc/eduwisp-backup
chmod 0755 /etc/eduwisp-backup
if [ ! -s "$VARIABILI" ]; then
  python3 - "$R" > "$VARIABILI" <<'P'
import json, os, sys

cartella = sys.argv[1]


def leggi(nome):
    p = os.path.join(cartella, nome)
    return open(p).read().strip("\n") if os.path.exists(p) else ""


v = {
    "eduwisp_bk_disk": leggi("disco_archivi"),
    "eduwisp_bk_ssh_port": int(leggi("porta") or 22),
    "eduwisp_bk_admin_networks": [leggi("amministrazione")],
    "eduwisp_bk_fail2ban_ignoreip": [leggi("amministrazione")],
    # Pannello web di gestione (ADR-0033): solo dalla rete di amministrazione.
    "eduwisp_bk_admin_only_ports": [9443],
    "eduwisp_bk_clients": [],
}
if leggi("email"):
    v.update({"eduwisp_bk_alert_email": leggi("email"), "eduwisp_bk_smtp_host": leggi("smtp"),
              "eduwisp_bk_smtp_port": int(leggi("smtp_porta") or 587), "eduwisp_bk_smtp_user": leggi("smtp_utente"),
              "eduwisp_bk_smtp_password": leggi("smtp_password")})
json.dump(v, sys.stdout, indent=1)
P
  chmod 0600 "$VARIABILI"
fi

: > "$REGISTRO"
umask 022
if ANSIBLE_ROLES_PATH=$BASE ANSIBLE_NOCOLOR=1 ANSIBLE_PIPELINING=1 ansible-playbook -i localhost, -c local \
    -e ansible_python_interpreter=/usr/bin/python3 -e "@$VARIABILI" "$BASE/primo-avvio/backup.yml" 2>&1 | tee "$REGISTRO" | grep --line-buffered '^TASK'; then
  find "$R" -type f -exec shred -u {} +
  rmdir "$R"
  touch "$STATO/fatto"
  IP=$(hostname -I | awk '{print $1}')
  # Primo accesso obbligatorio via SSH: si apre solo adesso, a firewall attivo.
  install -m 0755 "$BASE/primo-avvio/eduwisp-start-config" /usr/local/sbin/eduwisp-start-config
  install -m 0644 "$BASE"/primo-avvio/eduwisp-primo-accesso.{service,timer} /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable eduwisp-primo-accesso.service
  eduwisp-start-config riapri
  # Pannello web di gestione (ADR-0033): stesse reti di SSH, certificato proprio. Nessun sito web qui.
  python3 -c 'import json, sys; print(json.dumps({"porta": 9443, "reti": [sys.argv[1]], "nome": sys.argv[2], "sito": ""}))' \
    "$AMMINISTRAZIONE" "$NOME" > /etc/eduwisp-gestione/conf.json
  chmod 0644 /etc/eduwisp-gestione/conf.json
  PANNELLO=$(eduwisp-gestione certificato)
  systemctl enable --now eduwisp-gestione.service
  PORTA=$(sshd -T | awk '$1 == "port" {print $2; exit}')
  IMPRONTA=$(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub | awk '{print $2}')
  mkdir -p /etc/issue.d
  cat > /etc/issue.d/eduwisp-primo-accesso.issue <<F
PRIMO ACCESSO entro 24 ore, dalla rete di amministrazione:  ssh -p $PORTA root@$IP
Impronta del server (ED25519): $IMPRONTA
Scaduto? Entra qui come root e scrivi: eduwisp-start-config riapri

F
  cat > /etc/issue <<F

EduWISP Backup (alpha)   $NOME   IP $IP
Riceve solo archivi cifrati dai server EduWISP autorizzati: eduwisp-backup-server elenco
Pannello di gestione: https://$IP:9443  (utente admin, la password di root scelta nell'installatore)
Impronta del pannello (SHA-256): $PANNELLO

F
  cat /etc/issue
  systemctl is-active ssh nftables eduwisp-gestione | tr '\n' ' '
else
  echo "Configurazione non riuscita. Registro: $REGISTRO. Al prossimo avvio si riprova."
  exit 1
fi
