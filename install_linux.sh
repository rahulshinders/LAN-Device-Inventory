#!/bin/bash

echo "LAN Device Inventory Agent Installer (Linux)"
echo "=========================================="

if [ "$#" -ne 2 ]; then
    echo "Usage: ./install_linux.sh <server_url> <token>"
    echo "Example: ./install_linux.sh http://192.168.1.100:8000 my_secret_token"
    exit 1
fi

SERVER_URL=$1
TOKEN=$2

AGENT_DIR="$HOME/.local/share/lan_agent"
AGENT_FILE="$AGENT_DIR/agent.py"
CONFIG_FILE="$AGENT_DIR/agent_config.json"
SYSTEMD_DIR="$HOME/.config/systemd/user"
SERVICE_FILE="$SYSTEMD_DIR/lan_agent.service"

if [ ! -f "agent.py" ]; then
    echo "Error: agent.py not found. Please run this script from the project root."
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    echo "Error: python3 is not in your PATH. Please install Python 3."
    exit 1
fi

PYTHON_EXE=$(command -v python3)

echo "Creating installation directory: $AGENT_DIR"
mkdir -p "$AGENT_DIR"

echo "Copying agent.py..."
cp "agent.py" "$AGENT_FILE"

echo "Writing configuration..."
cat << EOF > "$CONFIG_FILE"
{
  "server_url": "$SERVER_URL",
  "token": "$TOKEN",
  "report_interval_seconds": 300
}
EOF

echo "Creating systemd user service..."
mkdir -p "$SYSTEMD_DIR"

cat << EOF > "$SERVICE_FILE"
[Unit]
Description=LAN Device Inventory Agent
After=network.target

[Service]
ExecStart=$PYTHON_EXE $AGENT_FILE
WorkingDirectory=$AGENT_DIR
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=default.target
EOF

echo "Enabling and starting service..."
systemctl --user daemon-reload
systemctl --user enable --now lan_agent.service

echo "Enabling linger for user $USER so the service runs when logged out..."
if command -v loginctl &> /dev/null; then
    sudo loginctl enable-linger $USER || echo "Warning: failed to enable linger. You might need to run: sudo loginctl enable-linger $USER"
else
    echo "Warning: loginctl not found. The agent may stop if you log out completely."
fi

echo ""
echo "Installation successful!"
echo "The agent will now run in the background."
echo ""
echo "UNINSTALL INSTRUCTIONS:"
echo "1. Run: systemctl --user disable --now lan_agent.service"
echo "2. Run: rm \"$SERVICE_FILE\""
echo "3. Run: systemctl --user daemon-reload"
echo "4. Run: rm -rf \"$AGENT_DIR\""
echo ""
