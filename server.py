import http.server
import socketserver
import sqlite3
import json
import time
import os
import argparse
from urllib.parse import urlparse

# Configuration
PORT = 8000
DB_FILE = 'inventory.db'
SHARED_TOKEN = os.environ.get('LAN_AGENT_TOKEN', 'default_secret_token') # Change in production

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS devices (
            device_id TEXT PRIMARY KEY,
            hostname TEXT,
            os_name TEXT,
            os_version TEXT,
            ip_addresses TEXT,
            mac_address TEXT,
            cpu_model TEXT,
            cpu_cores INTEGER,
            ram_total_gb REAL,
            ram_used_gb REAL,
            disk_total_gb REAL,
            disk_used_gb REAL,
            username TEXT,
            software TEXT,
            last_seen REAL
        )
    ''')
    conn.commit()
    conn.close()

def upsert_device(data):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Expected fields
    device_id = data.get('device_id', 'unknown')
    
    # Store lists as JSON
    ip_addresses = json.dumps(data.get('ip_addresses', []))
    software = json.dumps(data.get('software', []))
    
    now = time.time()
    
    cursor.execute('''
        INSERT INTO devices (
            device_id, hostname, os_name, os_version, ip_addresses, 
            mac_address, cpu_model, cpu_cores, ram_total_gb, ram_used_gb, 
            disk_total_gb, disk_used_gb, username, software, last_seen
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            hostname=excluded.hostname,
            os_name=excluded.os_name,
            os_version=excluded.os_version,
            ip_addresses=excluded.ip_addresses,
            mac_address=excluded.mac_address,
            cpu_model=excluded.cpu_model,
            cpu_cores=excluded.cpu_cores,
            ram_total_gb=excluded.ram_total_gb,
            ram_used_gb=excluded.ram_used_gb,
            disk_total_gb=excluded.disk_total_gb,
            disk_used_gb=excluded.disk_used_gb,
            username=excluded.username,
            software=excluded.software,
            last_seen=excluded.last_seen
    ''', (
        device_id, data.get('hostname'), data.get('os_name'), data.get('os_version'),
        ip_addresses, data.get('mac_address'), data.get('cpu_model'), data.get('cpu_cores'),
        data.get('ram_total_gb'), data.get('ram_used_gb'), data.get('disk_total_gb'),
        data.get('disk_used_gb'), data.get('username'), software, now
    ))
    conn.commit()
    conn.close()

def get_all_devices():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM devices ORDER BY last_seen DESC')
    rows = cursor.fetchall()
    conn.close()
    
    devices = []
    for row in rows:
        device = dict(row)
        device['ip_addresses'] = json.loads(device['ip_addresses']) if device['ip_addresses'] else []
        device['software'] = json.loads(device['software']) if device['software'] else []
        devices.append(device)
    return devices

def get_device(device_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM devices WHERE device_id = ?', (device_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        device = dict(row)
        device['ip_addresses'] = json.loads(device['ip_addresses']) if device['ip_addresses'] else []
        device['software'] = json.loads(device['software']) if device['software'] else []
        return device
    return None

class InventoryRequestHandler(http.server.BaseHTTPRequestHandler):
    
    def send_json_response(self, status, data):
        self.send_response(status)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def send_html_response(self, status, html):
        self.send_response(status)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))

    def do_POST(self):
        parsed_path = urlparse(self.path)
        if parsed_path.path == '/api/report':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            
            try:
                data = json.loads(post_data.decode('utf-8'))
            except json.JSONDecodeError:
                self.send_json_response(400, {"error": "Invalid JSON payload"})
                return

            if data.get('token') != SHARED_TOKEN:
                self.send_json_response(401, {"error": "Unauthorized: Invalid or missing token"})
                return

            upsert_device(data)
            self.send_json_response(200, {"status": "success"})
        else:
            self.send_json_response(404, {"error": "Not Found"})

    def do_GET(self):
        parsed_path = urlparse(self.path)
        
        if parsed_path.path == '/api/devices':
            devices = get_all_devices()
            self.send_json_response(200, devices)
            
        elif parsed_path.path == '/':
            devices = get_all_devices()
            html = self.generate_dashboard_html(devices)
            self.send_html_response(200, html)
            
        elif parsed_path.path.startswith('/device/'):
            device_id = parsed_path.path.split('/device/')[-1]
            device = get_device(device_id)
            if device:
                html = self.generate_device_detail_html(device)
                self.send_html_response(200, html)
            else:
                self.send_html_response(404, "<h1>Device Not Found</h1>")
                
        else:
            self.send_json_response(404, {"error": "Not Found"})

    def format_time_ago(self, timestamp):
        diff = time.time() - timestamp
        if diff < 60:
            return "just now"
        elif diff < 3600:
            return f"{int(diff // 60)} mins ago"
        elif diff < 86400:
            return f"{int(diff // 3600)} hours ago"
        else:
            return f"{int(diff // 86400)} days ago"

    def generate_dashboard_html(self, devices):
        now = time.time()
        
        rows = ""
        for d in devices:
            is_online = (now - d['last_seen']) <= 900 # 15 minutes
            status_badge = '<span class="badge online">Online</span>' if is_online else '<span class="badge offline">Offline</span>'
            time_ago = self.format_time_ago(d['last_seen'])
            
            ips = ", ".join(d['ip_addresses'][:2])
            if len(d['ip_addresses']) > 2: ips += "..."
            
            rows += f"""
            <tr onclick="window.location.href='/device/{d['device_id']}'" style="cursor: pointer;">
                <td>{d['hostname'] or 'Unknown'}</td>
                <td>{d['os_name']} {d['os_version']}</td>
                <td>{ips}</td>
                <td>{d['username']}</td>
                <td>{d['ram_total_gb']} GB</td>
                <td>{status_badge} <small>{time_ago}</small></td>
            </tr>
            """
            
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>LAN Device Inventory</title>
            <meta http-equiv="refresh" content="30">
            <style>
                body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #121212; color: #e0e0e0; margin: 0; padding: 20px; }}
                h1 {{ color: #ffffff; text-align: center; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 20px; background-color: #1e1e1e; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }}
                th, td {{ padding: 12px 15px; text-align: left; border-bottom: 1px solid #333; }}
                th {{ background-color: #2c2c2c; color: #ffffff; text-transform: uppercase; font-size: 14px; }}
                tr:hover {{ background-color: #2a2a2a; }}
                .badge {{ padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; margin-right: 8px; display: inline-block; width: 50px; text-align: center; }}
                .online {{ background-color: #2e7d32; color: white; }}
                .offline {{ background-color: #c62828; color: white; }}
                small {{ color: #aaa; }}
                .container {{ max-width: 1200px; margin: 0 auto; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h1>LAN Device Inventory</h1>
                <table>
                    <thead>
                        <tr>
                            <th>Hostname</th>
                            <th>OS</th>
                            <th>IP Addresses</th>
                            <th>User</th>
                            <th>RAM</th>
                            <th>Status / Last Seen</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
            </div>
        </body>
        </html>
        """

    def generate_device_detail_html(self, device):
        is_online = (time.time() - device['last_seen']) <= 900
        status = 'Online' if is_online else 'Offline'
        status_color = '#2e7d32' if is_online else '#c62828'
        time_ago = self.format_time_ago(device['last_seen'])
        
        ips = "<br>".join(device['ip_addresses'])
        
        software_list = "".join(f"<li>{sw}</li>" for sw in device['software']) if device['software'] else "<li>None reported</li>"
        
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>{device['hostname']} - Details</title>
            <style>
                body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #121212; color: #e0e0e0; margin: 0; padding: 20px; }}
                .container {{ max-width: 800px; margin: 0 auto; background-color: #1e1e1e; padding: 30px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }}
                h1 {{ color: #ffffff; border-bottom: 1px solid #333; padding-bottom: 10px; margin-top: 0; }}
                .back-link {{ display: inline-block; margin-bottom: 20px; color: #64b5f6; text-decoration: none; }}
                .back-link:hover {{ text-decoration: underline; }}
                .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 30px; }}
                .card {{ background-color: #252525; padding: 15px; border-radius: 6px; }}
                .card h3 {{ margin-top: 0; color: #90caf9; font-size: 16px; border-bottom: 1px solid #333; padding-bottom: 5px; }}
                .spec-row {{ display: flex; justify-content: space-between; margin-bottom: 8px; border-bottom: 1px dashed #333; padding-bottom: 4px; }}
                .spec-label {{ color: #aaa; }}
                .spec-value {{ font-weight: 500; text-align: right; }}
                .status-badge {{ background-color: {status_color}; color: white; padding: 4px 10px; border-radius: 12px; font-size: 14px; font-weight: bold; vertical-align: middle; }}
                .software-list {{ max-height: 400px; overflow-y: auto; background-color: #252525; padding: 15px; border-radius: 6px; }}
                ul {{ margin: 0; padding-left: 20px; }}
                li {{ padding: 4px 0; border-bottom: 1px solid #333; }}
                li:last-child {{ border-bottom: none; }}
            </style>
        </head>
        <body>
            <div class="container">
                <a href="/" class="back-link">&larr; Back to Dashboard</a>
                
                <h1>{device['hostname'] or 'Unknown Device'} <span class="status-badge">{status}</span></h1>
                <p style="color: #aaa;">Last seen: {time_ago} ({time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(device['last_seen']))})</p>
                
                <div class="grid">
                    <div class="card">
                        <h3>System Information</h3>
                        <div class="spec-row"><span class="spec-label">Device ID</span> <span class="spec-value" style="font-size: 0.8em;">{device['device_id']}</span></div>
                        <div class="spec-row"><span class="spec-label">OS</span> <span class="spec-value">{device['os_name']} {device['os_version']}</span></div>
                        <div class="spec-row"><span class="spec-label">User</span> <span class="spec-value">{device['username']}</span></div>
                    </div>
                    
                    <div class="card">
                        <h3>Network</h3>
                        <div class="spec-row"><span class="spec-label">MAC Address</span> <span class="spec-value">{device['mac_address']}</span></div>
                        <div class="spec-row"><span class="spec-label">IP Addresses</span> <span class="spec-value" style="text-align: right;">{ips}</span></div>
                    </div>
                    
                    <div class="card">
                        <h3>Hardware</h3>
                        <div class="spec-row"><span class="spec-label">CPU</span> <span class="spec-value">{device['cpu_model']}</span></div>
                        <div class="spec-row"><span class="spec-label">Cores</span> <span class="spec-value">{device['cpu_cores']}</span></div>
                        <div class="spec-row"><span class="spec-label">RAM</span> <span class="spec-value">{device['ram_used_gb']} GB / {device['ram_total_gb']} GB</span></div>
                        <div class="spec-row"><span class="spec-label">Disk</span> <span class="spec-value">{device['disk_used_gb']} GB / {device['disk_total_gb']} GB</span></div>
                    </div>
                </div>
                
                <h3>Installed Software ({len(device['software'])})</h3>
                <div class="software-list">
                    <ul>
                        {software_list}
                    </ul>
                </div>
            </div>
        </body>
        </html>
        """

import socket
import threading

def udp_discovery_listener():
    UDP_IP = "0.0.0.0"
    UDP_PORT = 8001
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((UDP_IP, UDP_PORT))
    print(f"UDP Discovery listener started on port {UDP_PORT}")
    
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            message = data.decode('utf-8').strip()
            if message == "LAN_INVENTORY_DISCOVERY_PING":
                reply = f"LAN_INVENTORY_DISCOVERY_PONG:{PORT}"
                sock.sendto(reply.encode('utf-8'), addr)
        except Exception as e:
            print(f"UDP Discovery error: {e}")

def run_server():
    init_db()
    
    udp_thread = threading.Thread(target=udp_discovery_listener, daemon=True)
    udp_thread.start()
    
    with socketserver.TCPServer(("0.0.0.0", PORT), InventoryRequestHandler) as httpd:
        print(f"Server started on http://0.0.0.0:{PORT}")
        print(f"Expecting token: {SHARED_TOKEN}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="LAN Device Inventory Server")
    parser.add_argument("--port", type=int, default=PORT, help="Port to listen on")
    parser.add_argument("--token", type=str, default=SHARED_TOKEN, help="Shared secret token for agents")
    args = parser.parse_args()
    
    PORT = args.port
    SHARED_TOKEN = args.token
    
    run_server()
