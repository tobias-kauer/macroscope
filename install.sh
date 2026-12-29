#!/bin/bash
set -euo pipefail
SOURCE=$(cd "$(dirname "$0")" && pwd)
ROOT="$HOME/exhibition"
mkdir -p "$ROOT/releases/initial" "$ROOT/state" "$HOME/.config/systemd/user" "$HOME/.config/autostart"
cp "$SOURCE"/{main.py,encoder.py,config.py,output.py,effect.py,effect.json,requirements.txt,encoder_test.py} "$ROOT/releases/initial/"
cp "$SOURCE/supervisor.py" "$ROOT/supervisor.py"
[ -f "$ROOT/config.json" ] || cp "$SOURCE/config.json" "$ROOT/config.json"
cp "$SOURCE/requirements.txt" "$ROOT/requirements.txt"
[ -f "$ROOT/state/current" ] || printf 'initial\n' > "$ROOT/state/current"
python3 -m venv --system-site-packages "$ROOT/venv"
cat > "$HOME/.config/systemd/user/exhibition.service" <<UNIT
[Unit]
Description=Exhibition application
StartLimitIntervalSec=120
StartLimitBurst=4
[Service]
Type=simple
ExecStart=$ROOT/venv/bin/python $ROOT/supervisor.py
Restart=on-failure
RestartSec=3
[Install]
WantedBy=default.target
UNIT
cat > "$HOME/.config/autostart/exhibition.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Exhibition
Exec=$ROOT/session-start.sh
X-GNOME-Autostart-enabled=true
DESKTOP
cat > "$ROOT/session-start.sh" <<'SESSION'
#!/bin/sh
systemctl --user import-environment DISPLAY WAYLAND_DISPLAY XDG_RUNTIME_DIR XDG_SESSION_TYPE XAUTHORITY
systemctl --user start exhibition.service
SESSION
chmod +x "$ROOT/session-start.sh"
systemctl --user daemon-reload
printf '%s\n' 'Installed. Log out and back in or reboot to start.'
