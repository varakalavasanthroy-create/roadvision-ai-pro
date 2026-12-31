#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
base=deploy/rpi5
if [[ -x .venv/bin/python3 ]]; then export PATH="$PWD/.venv/bin:$PATH"; fi
python3 -m scripts.hardware.validate_pinmux
python3 -m scripts.hardware.validate_radar_profiles
python3 scripts/check_license_firewall.py --strict
cc -std=c11 -Wall -Wextra -Werror -fsyntax-only "$base/slot.c"
if [[ ${1:---check} == --check ]]; then exit 0; fi
[[ $1 == --install && $EUID == 0 && $PWD == /opt/roadvision && $(uname -m) == aarch64 ]]
[[ $(tr -d '\0' </proc/device-tree/model) == *"Raspberry Pi 5"* ]]
[[ $2 =~ ^[a-zA-Z0-9_-]+$ && $3 =~ ^[a-zA-Z0-9_-]+$ ]]
for pin in /etc/roadvision/bench.json /etc/roadvision/session; do
  [[ -f $pin && ! -L $pin && $(stat -c %u "$pin") == 0 ]]
done
[[ $(stat -c %a /etc/roadvision/session) == 600 ]]
for unit in "$base"/*.service; do
  if systemctl is-active --quiet "$(basename "$unit")"; then exit 1; fi
done
id roadvision >/dev/null 2>&1 || useradd --system --user-group --shell /usr/sbin/nologin roadvision
chgrp roadvision /etc/roadvision/bench.json
chmod 640 /etc/roadvision/bench.json
cc -std=c11 -O2 -Wall -Wextra -Werror -shared -fPIC "$base/slot.c" -o slot.so
sed -e "s/@RADAR@/$2/g" -e "s/@CAMERA@/$3/g" "$base/99-roadvision-arch-c.rules" >/etc/udev/rules.d/99-roadvision-arch-c.rules
install -m644 "$base"/*.service /etc/systemd/system/
# Zeroed shared slot on every boot. A restarted process never truncates a live mapping.
printf 'd /run/roadvision 0750 root roadvision -\nf /run/roadvision/slot 0660 root roadvision -\n' >/etc/tmpfiles.d/roadvision.conf
systemd-tmpfiles --create /etc/tmpfiles.d/roadvision.conf
truncate -s 4168 /run/roadvision/slot
systemctl daemon-reload
udevadm control --reload-rules
echo 'Replug USB and review symlinks, overlay and credentials. Services left stopped. PHYSICAL_GATE_OPEN'
