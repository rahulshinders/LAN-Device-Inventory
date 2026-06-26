# LAN Device Inventory

A simple, standard-library-only system to track computers on your local network. It consists of a central dashboard server and a lightweight background agent that runs on Windows, macOS, and Linux devices to report hardware and software info.

## Architecture

*   **Server**: A single Python 3 script (`server.py`) using `http.server` and SQLite. It provides a web dashboard and an API for agents to report their status.
*   **Agent**: A cross-platform Python 3 script (`agent.py`) that periodically gathers system specs and installed software, posting it to the server.
*   **Installers**: Scripts for Windows, macOS, and Linux that configure the agent to run automatically in the background on startup or logon.

## Security Model

> [!WARNING]
> This system uses a **shared-secret token** model over **plain HTTP**.
> This is designed for trusted local networks (LANs) where simplicity is preferred over strict security. Data (including the token and system inventory) is transmitted unencrypted. If you need to deploy this over untrusted networks, you should place the server behind a reverse proxy (like Nginx or Caddy) to handle HTTPS.

## Collected Data

The agent explicitly collects ONLY the following information. There are no remote-control or file-browsing capabilities:

*   **Device ID**: A stable UUID derived from the device's primary MAC address.
*   **Hostname**: The network name of the computer.
*   **OS Name & Version**: e.g., Windows 10, macOS 14.1, Linux.
*   **IP Addresses**: Local IP addresses assigned to the machine.
*   **MAC Address**: Hardware address of the primary network interface.
*   **CPU Details**: Model string and logical core count.
*   **Memory**: Total RAM and currently used RAM (in GB).
*   **Storage**: Total disk space and used disk space on the primary drive (in GB).
*   **Username**: The currently logged-in user running the agent process.
*   **Installed Software**: A list of installed applications.
    *   *Windows*: Extracted from `Uninstall` registry keys via PowerShell.
    *   *macOS*: Extracted by listing the `/Applications` directory.
    *   *Linux*: Queried via `dpkg-query` (Debian/Ubuntu) or `rpm -qa` (RedHat/CentOS).

## Setup Instructions

### 1. Start the Server

On your main machine (where you want to view the dashboard):

1.  Ensure Python 3 is installed.
2.  Open a terminal in the project directory.
3.  Run the server:
    ```bash
    python server.py --port 8000 --token "your_super_secret_token"
    ```
4.  Open a web browser and go to `http://localhost:8000` to view the dashboard.

### 2. Install the Agent on Devices

On each device you want to track, run the appropriate installer. You will need the IP address of your server machine and the token you chose.

#### Windows
Run the installer from a Command Prompt (does not require Administrator):
```cmd
install_windows.bat http://<server_ip>:8000 your_super_secret_token
```

#### macOS
Run the installer from a terminal:
```bash
./install_macos.sh http://<server_ip>:8000 your_super_secret_token
```

#### Linux
Run the installer from a terminal:
```bash
./install_linux.sh http://<server_ip>:8000 your_super_secret_token
```

## Uninstall Instructions

To completely remove the agent from a tracked device, follow these steps:

### Windows
1. Open Command Prompt and run: `schtasks /delete /tn "LAN_Device_Inventory_Agent" /f`
2. Delete the directory: `%LOCALAPPDATA%\LAN_Agent`

### macOS
1. Open Terminal and run: `launchctl unload "$HOME/Library/LaunchAgents/com.user.lanagent.plist"`
2. Delete the plist: `rm "$HOME/Library/LaunchAgents/com.user.lanagent.plist"`
3. Delete the directory: `rm -rf "$HOME/Library/Application Support/LAN_Agent"`

### Linux
1. Open Terminal and run: `systemctl --user disable --now lan_agent.service`
2. Delete the service file: `rm "$HOME/.config/systemd/user/lan_agent.service"`
3. Reload systemd: `systemctl --user daemon-reload`
4. Delete the directory: `rm -rf "$HOME/.local/share/lan_agent"`
