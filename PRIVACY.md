# Privacy — eduwisp-backup-iso

L'installatore non invia dati a EduWISP. Si collega solo a Debian per scaricare il software.

Il server di backup riceve archivi **già cifrati** dai server EduWISP e non ha le chiavi per leggerli. Conserva i nomi e gli indirizzi dei server autorizzati, le loro chiavi SSH pubbliche e i registri di sistema. Le risposte dell'installatore (compresa la password della posta) restano sul disco solo fino al primo avvio, che le distrugge; la configurazione per gli avvisi resta in `/etc/eduwisp-backup/variabili.json`, leggibile solo da root.

🇬🇧 *The installer sends no data to EduWISP. The backup server stores only archives already encrypted by the EduWISP servers, without the keys to read them.*
