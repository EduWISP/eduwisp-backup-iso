# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Controllo delle risposte, senza grafica: ogni funzione restituisce il messaggio di errore o ""."""

import ipaddress
import re

NOME = re.compile(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _ip(testo):
    try:
        return ipaddress.IPv4Address(testo)
    except ValueError:
        return None


def dischi(r):
    if not r.get("disco", "").startswith("/dev/"):
        return "Scegli il disco del sistema."
    archivi = r.get("archivi", "")
    if archivi and (not archivi.startswith("/dev/") or archivi == r["disco"]):
        return "Archivi: scegli un altro disco, oppure «sullo stesso disco»."
    return ""


def rete(r):
    try:
        i = ipaddress.IPv4Interface(r["ip"])
    except ValueError:
        i = None
    if i is None or "/" not in r["ip"] or i.network.prefixlen > 30 or i.network.prefixlen < 8:
        return "Indirizzo IP: scrivilo con la maschera, per esempio 192.168.1.30/24."
    if i.ip in (i.network.network_address, i.network.broadcast_address):
        return "Indirizzo IP: questo è l'indirizzo della rete, non di un server."
    g = _ip(r["gateway"])
    if g is None or g not in i.network or g == i.ip:
        return "Gateway: deve essere un altro indirizzo della stessa rete."
    dns = r["dns"].split()
    if not dns or any(_ip(d) is None for d in dns):
        return "DNS: scrivi uno o più indirizzi IP, separati da spazi."
    return ""


def accesso(r):
    if not NOME.fullmatch(r["nome"]) or len(r["nome"]) > 253:
        return "Nome del server: completo e in minuscolo, per esempio backup.example.org."
    try:
        n = ipaddress.IPv4Network(r["amministrazione"])
    except ValueError:
        n = None
    if n is None or n.prefixlen < 8:
        return "Rete di amministrazione: per esempio 192.168.1.0/24."
    if not r["porta"].isdecimal() or not 1 <= int(r["porta"]) <= 65535 or int(r["porta"]) in (80, 443, 9443):
        return "Porta SSH: un numero da 1 a 65535, diverso da 80, 443 e 9443."
    return ""


def avvisi(r):
    """Facoltativi: senza email gli avvisi restano nel registro del server."""
    if not r.get("email"):
        return "" if not any(r.get(k) for k in ("smtp", "smtp_utente", "smtp_password")) else "Avvisi: manca l'email a cui mandarli."
    if not EMAIL.fullmatch(r["email"]):
        return "Email non valida."
    if not NOME.fullmatch(r.get("smtp", "")):
        return "Server di posta: per esempio mail.example.org."
    if not r.get("smtp_porta", "").isdecimal() or not 1 <= int(r["smtp_porta"]) <= 65535:
        return "Porta del server di posta: per esempio 587."
    if not r.get("smtp_utente") or not r.get("smtp_password"):
        return "Server di posta: servono utente e password (la posta parte solo con l'autenticazione)."
    return ""


def amministratore(r):
    if len(r["root"]) < 12:
        return "Password di root: almeno 12 caratteri."
    if r["root"] != r["root2"]:
        return "Le due password di root sono diverse."
    return ""


def rete_di(ip):
    """Rete di amministrazione proposta a partire dall'indirizzo del server."""
    try:
        return str(ipaddress.IPv4Interface(ip).network)
    except ValueError:
        return ""
