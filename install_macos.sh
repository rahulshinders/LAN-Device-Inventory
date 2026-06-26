#!/bin/bash

echo "LAN Device Inventory Agent Installer (macOS)"
echo "=========================================="

if [ "$#" -ne 2 ]; then
    echo "Usage: ./install_macos.sh <server_url> <token>"
    echo "Example: ./install_macos.sh http://192.168.1.100:8000 my_secret_token"
    exit 1
fi

SERVER_URL=$1
TOKEN=$2

AGENT_DIR="$HOME/Library/Application Support/LAN_Agent"
AGENT_FILE="$AGENT_DIR/agent.py"
CONFIG_FILE="$AGENT_DIR/agent_config.json"
PLIST_FILE="$HOME/Library/LaunchAgents/com.user.lanagent.plist"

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

echo "Creating LaunchAgent plist..."
mkdir -p "$HOME/Library/LaunchAgents"

cat << EOF > "$PLIST_FILE"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.user.lanagent</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_EXE</string>
        <string>$AGENT_FILE</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$AGENT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$AGENT_DIR/agent.log</string>
    <key>StandardErrorPath</key>
    <string>$AGENT_DIR/agent.error.log</string>
</dict>
</plist>
EOF

echo "Loading LaunchAgent..."
# Unload first just in case it already exists
launchctl unload "$PLIST_FILE" 2>/dev/null
launchctl load "$PLIST_FILE"

echo ""
echo "Installation successful!"
echo "The agent will now run in the background and start automatically on login."
echo ""
echo "UNINSTALL INSTRUCTIONS:"
echo "1. Run: launchctl unload \"$PLIST_FILE\""
echo "2. Run: rm \"$PLIST_FILE\""
echo "3. Run: rm -rf \"$AGENT_DIR\""
echo ""
