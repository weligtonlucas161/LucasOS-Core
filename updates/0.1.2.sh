#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL https://raw.githubusercontent.com/weligtonlucas161/LucasOS-Core/35377200c659606bf0f6deeff917107cee02b843/task-manager/monitor.py -o "$tmp/monitor.py"
sudo apt-get update
sudo apt-get install -y python3-gi python3-gi-cairo python3-psutil gir1.2-gtk-4.0 gir1.2-adw-1
/usr/bin/python3 -m py_compile "$tmp/monitor.py"
sudo install -Dm755 "$tmp/monitor.py" /usr/local/bin/lucasos-task-manager
cat > "$tmp/org.lucasos.TaskManager.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Gerenciador de Tarefas LucasOS
Exec=/usr/local/bin/lucasos-task-manager
Icon=utilities-system-monitor
Terminal=false
Categories=System;Monitor;
EOF
sudo install -Dm644 "$tmp/org.lucasos.TaskManager.desktop" /usr/local/share/applications/org.lucasos.TaskManager.desktop
echo 'Instalado. Execute lucasos-task-manager sem sudo.'
