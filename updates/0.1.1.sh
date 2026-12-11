#!/bin/bash
set -euo pipefail
if (( EUID == 0 )); then echo "Execute como usuário normal."; exit 1; fi
. /etc/os-release
[[ "$ID" == debian && "$VERSION_ID" == 13 && "$(uname -m)" == x86_64 ]] || { echo "Sistema incompatível"; exit 1; }
sudo apt-get update
sudo apt-get install -y curl ca-certificates xdg-utils
sudo install -d -m 0755 /usr/share/keyrings
sudo curl --fail --silent --show-error --location https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg -o /usr/share/keyrings/brave-browser-archive-keyring.gpg
sudo curl --fail --silent --show-error --location https://brave-browser-apt-release.s3.brave.com/brave-browser.sources -o /etc/apt/sources.list.d/brave-browser-release.sources
sudo dpkg --add-architecture i386
printf '%s\n' 'deb https://deb.debian.org/debian trixie contrib non-free non-free-firmware' | sudo tee /etc/apt/sources.list.d/lucasos-steam.list >/dev/null
sudo apt-get update
sudo apt-get install -y brave-browser steam-installer
xdg-settings set default-web-browser brave-browser.desktop
xdg-mime default brave-browser.desktop x-scheme-handler/http x-scheme-handler/https text/html
echo "Brave e Steam instalados."
