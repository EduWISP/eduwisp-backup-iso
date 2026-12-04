# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import risposte as R  # noqa: E402

BUONE = dict(disco="/dev/sda", archivi="", ip="192.168.1.30/24", gateway="192.168.1.1", dns="9.9.9.9",
             nome="backup.example.org", amministrazione="192.168.1.0/24", porta="2400",
             email="", smtp="", smtp_porta="587", smtp_utente="", smtp_password="",
             root="password-di-root-1", root2="password-di-root-1")
POSTA = dict(email="admin@example.org", smtp="mail.example.org", smtp_porta="587", smtp_utente="admin@example.org", smtp_password="x" * 12)


def test_risposte_buone():
    assert [f(BUONE) for f in (R.dischi, R.rete, R.accesso, R.avvisi, R.amministratore)] == [""] * 5
    assert R.avvisi({**BUONE, **POSTA}) == ""
    assert R.dischi({**BUONE, "archivi": "/dev/sdb"}) == ""


@pytest.mark.parametrize("controllo,campi", [
    (R.dischi, {"disco": ""}), (R.dischi, {"archivi": "/dev/sda"}), (R.dischi, {"archivi": "sdb"}),
    (R.rete, {"ip": "192.168.1.30"}), (R.rete, {"gateway": "10.0.0.1"}), (R.rete, {"dns": "x"}),
    (R.accesso, {"nome": "backup"}), (R.accesso, {"nome": "Backup.example.org"}), (R.accesso, {"amministrazione": "0.0.0.0/0"}),
    (R.accesso, {"porta": "9443"}), (R.accesso, {"porta": "443"}), (R.accesso, {"porta": "0"}),
    (R.avvisi, {"smtp": "mail.example.org"}), (R.avvisi, {**POSTA, "email": "x"}), (R.avvisi, {**POSTA, "smtp_password": ""}),
    (R.avvisi, {**POSTA, "smtp_porta": "porta"}),
    (R.amministratore, {"root": "corta", "root2": "corta"}), (R.amministratore, {"root2": "altra-password-1"}),
])
def test_risposte_sbagliate(controllo, campi):
    assert controllo({**BUONE, **campi})


def test_rete_di():
    assert R.rete_di("192.168.1.30/24") == "192.168.1.0/24"
