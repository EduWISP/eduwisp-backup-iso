#!/bin/bash
# Costruisce la ISO EduWISP Backup. Da root, su Debian 13.
#   sudo ./costruisci.sh <ansible-eduwisp-backup> <commit> <eduwisp-family-iso> <commit>
# Da eduwisp-family-iso, al commit indicato in COMUNE, arrivano le parti comuni: pannello di gestione,
# comodità di amministrazione, primo accesso SSH, logo e tema di avvio. Così il codice di sicurezza
# non è copiato in due posti.
# Servono: mmdebstrap squashfs-tools grub-pc-bin grub-common xorriso mtools dosfstools
# I pacchetti arrivano da Debian: apt ne verifica le firme.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
RUOLO=$1 COMMIT=$2 FAMILY=$3 COMMIT_COMUNE=$4
SPECCHIO=${SPECCHIO:-http://deb.debian.org/debian}
SICUREZZA=${SICUREZZA:-http://security.debian.org/debian-security}
[ "$(id -u)" = 0 ] || { echo "Serve root." >&2; exit 1; }
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(date +%s)}
VERSIONE=$(date +%Y%m%d)-alpha
OUT="$QUI/uscita/eduwisp-backup-$VERSIONE-amd64.iso"
[ ! -e "$OUT" ] || { echo "Esiste già: $OUT" >&2; exit 1; }
L=$(mktemp -d "$QUI/lavoro.XXXXXX"); trap 'rm -rf "${L:?}"' EXIT
mkdir -p "$QUI/uscita" "$L/iso/live" "$L/iso/eduwisp/installa/ansible-eduwisp-backup" "$L/iso/boot/grub" "$L/comune"
C="$L/comune"
git -c safe.directory='*' -C "$FAMILY" archive "$COMMIT_COMUNE" amministrazione gestione marchio/plymouth installatore-eduwisp primo-avvio | tar -x -C "$C"

FONTI=("deb $SPECCHIO trixie main non-free-firmware" "deb $SPECCHIO trixie-updates main non-free-firmware" "deb $SICUREZZA trixie-security main non-free-firmware")
COMUNI=linux-image-amd64,systemd-sysv,dbus,udev,kmod,iproute2,ifupdown,locales,console-setup,keyboard-configuration,cryptsetup,lvm2,ca-certificates
# Per chi amministra: niente compilatori né strumenti che servono solo a chi sviluppa.
AMMINISTRAZIONE=bash-completion,fastfetch,htop,screen,vim,less,wget,whois,iputils-ping,bind9-dnsutils,traceroute,tree,ncdu,qrencode

echo "== sistema da installare"
mmdebstrap --variant=important --components=main,non-free-firmware \
  --include="$COMUNI,systemd-cryptsetup,openssh-server,grub-pc-bin,grub-efi-amd64-bin,grub-efi-amd64-signed,shim-signed,grub2-common,ansible,curl,openssl,sudo,qemu-guest-agent,systemd-timesyncd,nano,plymouth,plymouth-label,fontconfig-config,fonts-dejavu-core,zstd,borgbackup,$AMMINISTRAZIONE" \
  --customize-hook="'$C/amministrazione/installa.sh' \"\$1\" backup" \
  --customize-hook="'$C/gestione/installa.sh' \"\$1\"" \
  --customize-hook='mkdir -p "$1/usr/share/plymouth/themes/eduwisp" "$1/usr/share/eduwisp"' \
  --customize-hook="sync-in '$C/marchio/plymouth' /usr/share/plymouth/themes/eduwisp" \
  --customize-hook="copy-in '$QUI/marchio/grub' /usr/share/eduwisp" \
  --customize-hook='chown -R 0:0 "$1/usr/share/plymouth/themes/eduwisp" "$1/usr/share/eduwisp"; chmod -R u=rwX,go=rX "$1/usr/share/plymouth/themes/eduwisp" "$1/usr/share/eduwisp"' \
  --customize-hook='echo FRAMEBUFFER=y > "$1/etc/initramfs-tools/conf.d/eduwisp"; chroot "$1" plymouth-set-default-theme eduwisp; chroot "$1" update-initramfs -u -k all; chroot "$1" sh -c "lsinitramfs /boot/initrd.img-*" > "$1/tmp/elenco"; grep -q eduwisp.script "$1/tmp/elenco"; grep -q bochs.ko "$1/tmp/elenco"; rm "$1/tmp/elenco"' \
  --customize-hook='echo "it_IT.UTF-8 UTF-8" > "$1/etc/locale.gen"; chroot "$1" locale-gen; echo LANG=it_IT.UTF-8 > "$1/etc/default/locale"; ln -sf /usr/share/zoneinfo/Europe/Rome "$1/etc/localtime"; echo Europe/Rome > "$1/etc/timezone"; rm -f "$1"/etc/ssh/ssh_host_*; chroot "$1" passwd -l root' \
  --customize-hook="copy-out /usr/lib/shim /usr/lib/grub/x86_64-efi-signed '$L'" \
  trixie "$L/sistema.tar" "${FONTI[@]}"
mkdir -p "$L/iso/eduwisp"
mksquashfs - "$L/iso/eduwisp/sistema.squashfs" -tar -root-mode 0755 -root-uid 0 -root-gid 0 -comp zstd -Xcompression-level 15 -quiet -no-progress < "$L/sistema.tar"
rm "$L/sistema.tar"

echo "== installatore"
mkdir "$L/installatore"
cp "$QUI"/installatore-backup/{interfaccia.py,motore.py,risposte.py} "$L/installatore/"
cp "$C"/installatore-eduwisp/{eduwisp-mark.svg,eduwisp-installatore.service,avvia.sh} "$L/installatore/"
mmdebstrap --variant=important --components=main,non-free-firmware \
  --include="$COMUNI,live-boot,live-boot-initramfs-tools,gdisk,parted,dosfstools,e2fsprogs,squashfs-tools,xserver-xorg-core,xserver-xorg-input-libinput,xserver-xorg-video-fbdev,xserver-xorg-video-vesa,xinit,x11-xserver-utils,x11-xkb-utils,openbox,python3-gi,gir1.2-gtk-3.0,librsvg2-common,fonts-dejavu-core,adwaita-icon-theme" \
  --customize-hook="copy-in '$L/installatore' /opt" \
  --customize-hook='chown -R 0:0 "$1/opt/installatore"' \
  --customize-hook='echo "it_IT.UTF-8 UTF-8" > "$1/etc/locale.gen"; chroot "$1" locale-gen; echo LANG=it_IT.UTF-8 > "$1/etc/default/locale"; echo eduwisp-installatore > "$1/etc/hostname"; mv "$1/opt/installatore/eduwisp-installatore.service" "$1/etc/systemd/system/"; chmod 0755 "$1"/opt/installatore/*.py "$1/opt/installatore/avvia.sh"; chroot "$1" systemctl enable eduwisp-installatore.service; chroot "$1" systemctl mask getty@tty1.service; chroot "$1" passwd -l root' \
  --customize-hook="copy-out /boot '$L'" \
  trixie "$L/live.tar" "${FONTI[@]}"
mksquashfs - "$L/iso/live/filesystem.squashfs" -tar -root-mode 0755 -root-uid 0 -root-gid 0 -comp zstd -Xcompression-level 15 -quiet -no-progress < "$L/live.tar"
rm "$L/live.tar"
cp "$L"/boot/vmlinuz-* "$L/iso/live/vmlinuz"
cp "$L"/boot/initrd.img-* "$L/iso/live/initrd.img"

echo "== ruolo e primo avvio"
git -c safe.directory='*' -C "$RUOLO" archive "$COMMIT" | tar -x -C "$L/iso/eduwisp/installa/ansible-eduwisp-backup"
cp -r "$QUI/primo-avvio" "$L/iso/eduwisp/installa/"
cp "$C"/primo-avvio/{eduwisp-start-config,eduwisp-primo-accesso.service,eduwisp-primo-accesso.timer} "$L/iso/eduwisp/installa/primo-avvio/"
{ echo "EduWISP Backup $VERSIONE"
  echo "ansible-eduwisp-backup $(git -c safe.directory='*' -C "$RUOLO" rev-parse "$COMMIT")"
  echo "eduwisp-family-iso (parti comuni) $(git -c safe.directory='*' -C "$FAMILY" rev-parse "$COMMIT_COMUNE")"; } > "$L/iso/eduwisp/installa/versione"

cp -r "$QUI/marchio/grub" "$L/iso/boot/grub/eduwisp"
cat > "$L/iso/boot/grub/grub.cfg" <<'G'
search --no-floppy --set=root --label EDUWISP_BACKUP
if [ "$grub_platform" = pc ]; then insmod all_video; insmod gfxterm; insmod png; insmod gfxmenu; fi
# Con Secure Boot vale solo il carattere dentro il GRUB firmato.
if loadfont unicode || loadfont /boot/grub/fonts/unicode.pf2; then
  set gfxmode=1024x768,auto
  terminal_output gfxterm
  set theme=/boot/grub/eduwisp/theme.txt
fi
set timeout=10
set default=0
set color_normal=light-gray/black
set color_highlight=white/blue
set menu_color_normal=white/black
set menu_color_highlight=white/blue
menuentry 'Installa EduWISP Backup (alpha)' {
  linux /live/vmlinuz boot=live noprompt noeject eduwisp.installatore quiet
  initrd /live/initrd.img
}
menuentry 'Installa EduWISP Backup (alpha), grafica semplice' {
  linux /live/vmlinuz boot=live noprompt noeject eduwisp.installatore nomodeset quiet
  initrd /live/initrd.img
}
G
# UEFI con Secure Boot: shim e GRUB firmati, presi dai pacchetti Debian appena verificati.
mkdir -p "$L/iso/.disk"
cp "$L/iso/eduwisp/installa/versione" "$L/iso/.disk/info"
dd if=/dev/zero of="$L/esp.img" bs=1M count=12 status=none
mkfs.vfat -n EFI "$L/esp.img" > /dev/null
mmd -i "$L/esp.img" ::/EFI ::/EFI/BOOT
mcopy -i "$L/esp.img" "$L/shim/shimx64.efi.signed" ::/EFI/BOOT/BOOTX64.EFI
mcopy -i "$L/esp.img" "$L/shim/mmx64.efi.signed" ::/EFI/BOOT/mmx64.efi
mcopy -i "$L/esp.img" "$L/x86_64-efi-signed/gcdx64.efi.signed" ::/EFI/BOOT/grubx64.efi

grub-mkrescue -d /usr/lib/grub/i386-pc -o "$OUT" "$L/iso" -V EDUWISP_BACKUP \
  -append_partition 2 0xef "$L/esp.img" -appended_part_as_gpt \
  -eltorito-alt-boot -e --interval:appended_partition_2:all:: -no-emul-boot 2>&1 | tail -3
(cd "$QUI/uscita" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
[ -z "${SUDO_UID:-}" ] || chown -R "$SUDO_UID:$SUDO_GID" "$QUI/uscita"
echo "Creata: $OUT"
