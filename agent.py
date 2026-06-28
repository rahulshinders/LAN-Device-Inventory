import os
import sys
import json
import time
import uuid
import platform
import socket
import subprocess
import urllib.request
import urllib.error
import shutil
import tkinter as tk
from tkinter import messagebox, simpledialog

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

AGENT_DIR = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'LAN_Agent')
CONFIG_FILE = os.path.join(AGENT_DIR, 'agent_config.json')
AGENT_EXE_NAME = 'LAN_Agent.exe'
DEST_EXE_PATH = os.path.join(AGENT_DIR, AGENT_EXE_NAME)

def discover_server():
    import select
    
    UDP_PORT = 8001
    message = b"LAN_INVENTORY_DISCOVERY_PING"
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(2.0)
    
    for attempt in range(3):
        try:
            sock.sendto(message, ('<broadcast>', UDP_PORT))
            
            while True:
                ready = select.select([sock], [], [], 2.0)
                if ready[0]:
                    data, addr = sock.recvfrom(1024)
                    response = data.decode('utf-8')
                    if response.startswith("LAN_INVENTORY_DISCOVERY_PONG:"):
                        port = response.split(":")[1]
                        server_ip = addr[0]
                        return f"http://{server_ip}:{port}"
                else:
                    break
        except Exception:
            pass
            
    return None

def create_startup_shortcut():
    startup_folder = os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs\Startup')
    shortcut_path = os.path.join(startup_folder, 'LAN_Agent.lnk')
    
    # Create a temporary VBS script to generate the .lnk shortcut
    vbs_path = os.path.join(AGENT_DIR, 'create_shortcut.vbs')
    with open(vbs_path, 'w') as f:
        f.write(f'''
Set oWS = WScript.CreateObject("WScript.Shell")
sLinkFile = "{shortcut_path}"
Set oLink = oWS.CreateShortcut(sLinkFile)
oLink.TargetPath = "{DEST_EXE_PATH}"
oLink.WorkingDirectory = "{AGENT_DIR}"
oLink.Description = "LAN Device Inventory Agent"
oLink.Save
''')
    subprocess.call(['cscript.exe', '/nologo', vbs_path], creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        os.remove(vbs_path)
    except:
        pass

def self_install():
    # If we are already running from the destination, do nothing
    current_exe = sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(__file__)
    
    # If running from source (agent.py), just continue (useful for testing)
    if not getattr(sys, 'frozen', False) and not sys.argv[-1] == '--install':
        return

    if current_exe.lower() == DEST_EXE_PATH.lower():
        return

    # This is the first run!
    if not os.path.exists(CONFIG_FILE):
        server_url = discover_server()
        if not server_url:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Discovery Failed", "Could not find the LAN Device Inventory server on the local network.\n\nMake sure the server is running on the main computer and you are on the same Wi-Fi.")
            sys.exit(1)
            
        os.makedirs(AGENT_DIR, exist_ok=True)
        with open(CONFIG_FILE, 'w') as f:
            json.dump({
                "token": "my_secret_token",
                "report_interval_seconds": 300
            }, f)
    
    # Copy ourselves to the destination
    try:
        shutil.copy2(current_exe, DEST_EXE_PATH)
    except Exception as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Error", f"Failed to install: {e}")
        sys.exit(1)
        
    create_startup_shortcut()
    
    # Launch the installed version
    subprocess.Popen([DEST_EXE_PATH], creationflags=subprocess.CREATE_NO_WINDOW)
    
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo("Success", "LAN Agent installed successfully!\n\nIt automatically found the server and will now run silently in the background.")
    sys.exit(0)

def load_config():
    if not os.path.exists(CONFIG_FILE):
        return None
    with open(CONFIG_FILE, 'r') as f:
        return json.load(f)

def get_mac_address():
    mac_num = uuid.getnode()
    mac = ':'.join(("%012X" % mac_num)[i:i+2] for i in range(0, 12, 2))
    return mac

def get_device_id(mac_address):
    return str(uuid.uuid5(uuid.NAMESPACE_OID, mac_address))

def get_ip_addresses():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return [ip]
    except Exception:
        return ["127.0.0.1"]

def get_cpu_model():
    system = platform.system()
    try:
        if system == "Windows":
            return platform.processor()
        elif system == "Darwin":
            out = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
            return out.decode('utf-8')
        elif system == "Linux":
            with open("/proc/cpuinfo", "r") as f:
                for line in f:
                    if "model name" in line:
                        return line.split(":")[1].strip()
    except Exception:
        pass
    return platform.processor() or "Unknown CPU"

def get_ram_info():
    if HAS_PSUTIL:
        mem = psutil.virtual_memory()
        return round(mem.total / (1024**3), 2), round(mem.used / (1024**3), 2)
    
    system = platform.system()
    try:
        if system == "Windows":
            try:
                out = subprocess.check_output("wmic OS get FreePhysicalMemory,TotalVisibleMemorySize /Value", shell=True, stderr=subprocess.DEVNULL)
                lines = out.decode('utf-8').strip().split('\n')
            except Exception:
                # WMIC is deprecated/removed in some Windows 11 versions, fallback to PowerShell
                ps_cmd = "$os = Get-CimInstance Win32_OperatingSystem; Write-Output ('TotalVisibleMemorySize=' + $os.TotalVisibleMemorySize); Write-Output ('FreePhysicalMemory=' + $os.FreePhysicalMemory)"
                out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_cmd], stderr=subprocess.DEVNULL)
                lines = out.decode('utf-8').strip().split('\n')
                
            total_kb = free_kb = 0
            for line in lines:
                if 'TotalVisibleMemorySize' in line:
                    total_kb = int(line.split('=')[1])
                elif 'FreePhysicalMemory' in line:
                    free_kb = int(line.split('=')[1])
            if total_kb > 0:
                total_gb = total_kb / (1024**2)
                used_gb = (total_kb - free_kb) / (1024**2)
                return round(total_gb, 2), round(used_gb, 2)
                
        elif system == "Darwin":
            total_out = subprocess.check_output(["sysctl", "-n", "hw.memsize"]).strip()
            total_gb = int(total_out) / (1024**3)
            return round(total_gb, 2), 0.0
            
        elif system == "Linux":
            with open("/proc/meminfo", "r") as f:
                meminfo = {}
                for line in f:
                    parts = line.split()
                    meminfo[parts[0].strip(':')] = int(parts[1])
            total_gb = meminfo['MemTotal'] / (1024**2)
            available_gb = meminfo['MemAvailable'] / (1024**2)
            used_gb = total_gb - available_gb
            return round(total_gb, 2), round(used_gb, 2)
    except Exception as e:
        pass
    return 0.0, 0.0

def get_disk_info():
    try:
        path = "C:\\" if platform.system() == "Windows" else "/"
        usage = shutil.disk_usage(path)
        return round(usage.total / (1024**3), 2), round(usage.used / (1024**3), 2)
    except Exception:
        return 0.0, 0.0

def get_installed_software():
    system = platform.system()
    software = []
    try:
        if system == "Windows":
            ps_script = r"""
            Get-ItemProperty HKLM:\Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*, HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\* | 
            Select-Object DisplayName | 
            Where-Object { $_.DisplayName -ne $null } | 
            Select-Object -ExpandProperty DisplayName |
            Sort-Object -Unique
            """
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_script], stderr=subprocess.DEVNULL)
            software = [line.strip() for line in out.decode('utf-8', errors='ignore').split('\n') if line.strip()]
            
        elif system == "Darwin":
            out = subprocess.check_output(["ls", "/Applications"], stderr=subprocess.DEVNULL)
            software = [app.replace('.app', '') for app in out.decode('utf-8').split('\n') if app.endswith('.app')]
            
        elif system == "Linux":
            try:
                out = subprocess.check_output(["dpkg-query", "-W", "-f=${Package}\n"], stderr=subprocess.DEVNULL)
                software = [line.strip() for line in out.decode('utf-8').split('\n') if line.strip()]
            except FileNotFoundError:
                try:
                    out = subprocess.check_output(["rpm", "-qa"], stderr=subprocess.DEVNULL)
                    software = [line.strip() for line in out.decode('utf-8').split('\n') if line.strip()]
                except FileNotFoundError:
                    pass
    except Exception as e:
        pass
    return software

def collect_data():
    mac_address = get_mac_address()
    ram_total, ram_used = get_ram_info()
    disk_total, disk_used = get_disk_info()
    
    try:
        username = os.getlogin()
    except Exception:
        username = os.environ.get('USER', os.environ.get('USERNAME', 'unknown'))

    data = {
        "device_id": get_device_id(mac_address),
        "hostname": socket.gethostname(),
        "os_name": platform.system(),
        "os_version": platform.version() or platform.release(),
        "ip_addresses": get_ip_addresses(),
        "mac_address": mac_address,
        "cpu_model": get_cpu_model(),
        "cpu_cores": os.cpu_count() or 1,
        "ram_total_gb": ram_total,
        "ram_used_gb": ram_used,
        "disk_total_gb": disk_total,
        "disk_used_gb": disk_used,
        "username": username,
        "software": get_installed_software()
    }
    return data

def post_data(config, data):
    url = f"{config['server_url'].rstrip('/')}/api/report"
    data['token'] = config['token']
    
    payload = json.dumps(data).encode('utf-8')
    req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'}, method='POST')
    
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            pass
    except Exception as e:
        pass

def main():
    # If run as a frozen exe or with --install, perform self-installation
    self_install()
    
    config = load_config()
    if not config:
        # Should not happen since self_install handles it
        sys.exit(1)
        
    interval = config.get('report_interval_seconds', 300)
    
    while True:
        try:
            server_url = discover_server()
            if server_url:
                config['server_url'] = server_url
                data = collect_data()
                post_data(config, data)
        except Exception as e:
            pass
        
        time.sleep(interval)

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        print(json.dumps(collect_data(), indent=2))
        sys.exit(0)
    main()
