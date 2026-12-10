#!/usr/bin/env bash
# Prepare a Linux machine for FaultRegret's live crash demo (run as root, e.g. inside the UTM VM).
#  - installs the file-system tools and Python packages the paper's harness and pricing use
#  - creates the reflink-capable XFS work area the power-loss snapshot needs (default /mnt/rl, 8 GB image file)
# Safe to run again: it only does what is missing.
set -euo pipefail
WORK=${FAULTREGRET_WORK:-/mnt/rl}
IMG=${FAULTREGRET_WORK_IMG:-/var/lib/faultregret/rl.img}
SIZE=${FAULTREGRET_WORK_SIZE:-8G}

if [ "$(id -u)" != 0 ]; then echo "run as root: sudo $0" >&2; exit 1; fi

need=""
command -v mkfs.xfs   >/dev/null || need="$need xfsprogs"
command -v mkfs.btrfs >/dev/null || need="$need btrfs-progs"
command -v mkfs.ext4  >/dev/null || need="$need e2fsprogs"
command -v losetup    >/dev/null || need="$need util-linux"
command -v python3    >/dev/null || need="$need python3"
python3 -c 'import numpy' 2>/dev/null || need="$need python3-numpy"
python3 -c 'import scipy' 2>/dev/null || need="$need python3-scipy"
python3 -c 'import yaml'  2>/dev/null || need="$need python3-yaml"
if [ -n "$need" ]; then
  echo "installing:$need"
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $need
fi
modprobe loop 2>/dev/null || true
modprobe xfs 2>/dev/null || true
modprobe btrfs 2>/dev/null || true

if ! mountpoint -q "$WORK"; then
  mkdir -p "$(dirname "$IMG")" "$WORK"
  if [ ! -f "$IMG" ]; then truncate -s "$SIZE" "$IMG"; mkfs.xfs -q -m reflink=1 "$IMG"; fi
  mount -o loop "$IMG" "$WORK"
fi
# reflink check: the atomic snapshot of the power cut depends on it
t="$WORK/.reflink-test"; head -c 4096 /dev/zero > "$t"
if cp --reflink=always "$t" "$t.2" 2>/dev/null; then echo "reflink: ok ($WORK)"; else echo "reflink: NOT supported in $WORK" >&2; exit 1; fi
rm -f "$t" "$t.2"
for fs in ext4 xfs btrfs; do grep -qw "$fs" /proc/filesystems && echo "kernel: $fs ok" || echo "kernel: $fs MISSING" >&2; done
# the `fr` command for the terminal demo
here=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
chmod +x "$here/bin/fr"; ln -sf "$here/bin/fr" /usr/local/bin/fr && echo "command: fr installed (try: sudo fr disk xfs)"
# `fr` without typing sudo or a password, for the user who ran this script (a demo VM: this is root access)
u=${SUDO_USER:-}
if [ -n "$u" ] && [ "$u" != root ] && [ -d /etc/sudoers.d ]; then
  echo "$u ALL=(root) NOPASSWD: /usr/local/bin/fr" > /etc/sudoers.d/faultregret
  chmod 440 /etc/sudoers.d/faultregret
  if visudo -cf /etc/sudoers.d/faultregret >/dev/null; then echo "fr: runs without sudo for $u"; else rm -f /etc/sudoers.d/faultregret; fi
fi
# the FaultRegret title right after login (00- runs before Ubuntu's own lines), with the demo's next commands
if [ -d /etc/update-motd.d ]; then
  rm -f /etc/update-motd.d/05-faultregret
  printf '#!/bin/sh\n[ -x /usr/local/bin/fr ] && /usr/local/bin/fr banner --color --login\n' > /etc/update-motd.d/00-faultregret
  chmod +x /etc/update-motd.d/00-faultregret && echo "login banner: installed"
  # quieter login screen for the demo (update, ESM and help notices); undo with: sudo chmod +x /etc/update-motd.d/*
  for f in 10-help-text 50-motd-news 88-esm-announce 90-updates-available 91-contract-ua-esm-status 91-release-upgrade 95-hwe-eol; do
    [ -f "/etc/update-motd.d/$f" ] && chmod -x "/etc/update-motd.d/$f"
  done
fi
echo "ready. Before class: fr eval, then fr e2e. In class: fr setup, fr live, fr report."
