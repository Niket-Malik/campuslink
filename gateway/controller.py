"""Root-owned controller. The socket grants only validated, bounded lab policy operations.

No arbitrary command execution, path selection, interface selection, or configuration
changes are accepted from the web process. Run only on the isolated gateway VM.
"""
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import subprocess
import sys
import time
import uuid


class BindingUnavailable(ValueError):
    """The client's DHCP or link-layer identity is no longer valid."""


def run(*args, stdin=None, optional=False):
    result = subprocess.run(list(args), input=stdin, text=True, capture_output=True, timeout=10)
    if result.returncode and not optional:
        raise RuntimeError(f'{args[0]} failed: {result.stderr[:300]}')
    return result.stdout


def validate_config(c):
    for key in ('lan','wan'):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}',c[key]):
            raise ValueError('Invalid interface')
    if c['lan'] == c['wan']:
        raise ValueError('LAN and WAN must be different')
    net = ipaddress.IPv4Network(c['subnet'])
    private_ranges = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
    if net.prefixlen != 24 or not any(net.subnet_of(ipaddress.IPv4Network(r)) for r in private_ranges):
        raise ValueError('Use an isolated private /24 lab subnet')
    gateway = ipaddress.IPv4Address(c['gateway'])
    if gateway not in net or gateway in (net.network_address, net.broadcast_address):
        raise ValueError('Gateway must be a usable LAN address')
    if net.network_address + 100 <= gateway <= net.network_address + 199:
        raise ValueError('Gateway must be outside the DHCP pool (.100–.199)')
    return c


class Gateway:
    def __init__(self, config):
        self.c = validate_config(config)
        self.epoch = uuid.uuid4().hex
        self.ids = set()
        self.tc_ids = set()
        self.pins = {}
        self.policies = {}

    def nft(self, rules):
        return run('nft','-f','-',stdin=rules)

    def setup(self):
        c=self.c; lan=c['lan']; wan=c['wan']; net=c['subnet']
        # Replace the old rules in one transaction, keeping the denying policy
        # in place if loading the replacement fails during a restart.
        self.nft(f'''add table inet campus
delete table inet campus
table inet campus {{
 set authorized {{ type ipv4_addr . ether_addr; flags timeout; timeout 20s; }}
 set downloads {{ type ipv4_addr; flags timeout; timeout 20s; }}
 chain up {{ }}
 chain down {{ }}
 chain input {{ type filter hook input priority -10; policy accept;
  iifname "{lan}" meta nfproto ipv6 drop
  iifname "{lan}" udp dport {{ 53, 67 }} accept
  iifname "{lan}" tcp dport {{ 53, 80, 443 }} accept
  iifname "{lan}" drop
 }}
 chain forward {{ type filter hook forward priority -10; policy accept;
  iifname "{lan}" oifname "{wan}" ip saddr . ether saddr @authorized jump up
  iifname "{wan}" oifname "{lan}" ip daddr @downloads ct state established,related jump down
  iifname "{lan}" drop
  oifname "{lan}" drop
 }}
 chain captive_redirect {{ type nat hook prerouting priority dstnat; policy accept;
  iifname "{lan}" ip saddr . ether saddr @authorized return
  iifname "{lan}" tcp dport 80 redirect to :80
 }}
 chain source_nat {{ type nat hook postrouting priority srcnat; policy accept;
  oifname "{wan}" ip saddr {net} masquerade
 }}
}}''')
        # Own both egress roots. Upload uses WAN egress marks before SNAT;
        # download uses LAN egress marks after reverse NAT. Gateway services use default.
        for dev in (lan,wan):
            run('tc','qdisc','replace','dev',dev,'root','handle','1:','htb','default','fffe')
            run('tc','class','replace','dev',dev,'parent','1:','classid','1:fffe','htb','rate','1000mbit','ceil','1000mbit')
        run('sysctl', '-w', 'net.ipv4.ip_forward=1')

    def binding(self, ip):
        address=ipaddress.IPv4Address(ip)
        if address not in ipaddress.IPv4Network(self.c['subnet']) or str(address)==self.c['gateway']:
            raise BindingUnavailable('Client is outside the student network')
        trusted = self.c.get('static_bindings', {}).get(str(address))
        if not trusted:
            lease_file=Path('/var/lib/misc/dnsmasq.leases')
            try:
                leases = lease_file.read_text(encoding='utf-8').splitlines()
            except FileNotFoundError:
                leases = []
            for line in leases:
                fields=line.split()
                if len(fields)>=3 and fields[2]==str(address) and fields[0].isascii() and fields[0].isdigit() and (int(fields[0])==0 or int(fields[0])>time.time()):
                    trusted=fields[1]
                    break
        if not trusted or not re.fullmatch(r'[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}',trusted):
            raise BindingUnavailable('No valid DHCP or configured static binding for client')
        neighbors=json.loads(run('ip','-j','neigh','show','to',str(address),'dev',self.c['lan']))
        if not any(n.get('lladdr','').lower()==trusted.lower() for n in neighbors):
            raise BindingUnavailable('Observed neighbor disagrees with the DHCP binding; retry from the assigned client')
        return trusted.lower()

    def validate_client(self, client):
        if not isinstance(client, dict) or set(client) != {'id','ip','mac','download','upload'}:
            raise ValueError('Unexpected client fields')
        for key,low,high in [('id',1,60000),('download',128,100000),('upload',128,100000)]:
            if type(client[key]) is not int or not low<=client[key]<=high:
                raise ValueError('Invalid bounded policy value')
        if not isinstance(client['ip'], str) or not isinstance(client['mac'], str):
            raise ValueError('Invalid client IP or MAC')
        if str(ipaddress.IPv4Address(client['ip'])) != client['ip'] or not re.fullmatch(r'[0-9a-f]{2}(:[0-9a-f]{2}){5}', client['mac']):
            raise ValueError('Invalid client IP or MAC')

    def snapshot(self):
        obj=json.loads(run('nft','-j','list','table','inet','campus'))
        counters={}
        for item in obj.get('nftables',[]):
            counter=item.get('counter',{})
            match=re.fullmatch(r'c(\d+)_(up|down)',counter.get('name',''))
            if match:
                counters.setdefault(match[1],{'up':0,'down':0})[match[2]]=counter.get('bytes',0)
        return dict(epoch=self.epoch,counters=counters,available=True)

    def reconcile(self, clients):
        if not isinstance(clients,list) or len(clients)>200:
            raise ValueError('Maximum 200 lab clients')
        for client in clients:
            self.validate_client(client)
        if len({c['id'] for c in clients})!=len(clients) or len({c['ip'] for c in clients})!=len(clients):
            raise ValueError('Duplicate client identity')
        eligible, rejected = [], []
        for client in clients:
            try:
                if client['mac'] != self.binding(client['ip']):
                    raise BindingUnavailable('Client binding changed')
            except BindingUnavailable:
                rejected.append(client['id'])
            else:
                eligible.append(client)
        clients = eligible
        desired={c['id'] for c in clients}
        # Program shaping before granting authorization. Replacing classes is idempotent.
        for client in clients:
            sid=client['id']; minor=f'{sid:x}'
            self.tc_ids.add(sid)
            if self.policies.get(sid) != (client['download'],client['upload']):
                for dev,rate in ((self.c['lan'],client['download']),(self.c['wan'],client['upload'])):
                    run('tc','class','replace','dev',dev,'parent','1:','classid',f'1:{minor}','htb','rate',f'{rate}kbit','ceil',f'{rate}kbit','quantum','1514')
                    run('tc','qdisc','replace','dev',dev,'parent',f'1:{minor}','handle',f'{sid+1024:x}:','fq_codel')
                    run('tc','filter','replace','dev',dev,'parent','1:','protocol','ip','prio',str(sid),'handle',str(sid),'fw','flowid',f'1:{minor}')
                self.policies[sid]=(client['download'],client['upload'])
            if self.pins.get(client['ip']) != client['mac']:
                run('ip','neigh','replace',client['ip'],'lladdr',client['mac'],'nud','permanent','dev',self.c['lan'])
                self.pins[client['ip']] = client['mac']
        rules=['flush chain inet campus up','flush chain inet campus down','flush set inet campus authorized','flush set inet campus downloads']
        for client in clients:
            sid=client['id']; ip=client['ip']; mac=client['mac']
            if sid not in self.ids:
                rules.extend([f'add counter inet campus c{sid}_up',f'add counter inet campus c{sid}_down'])
            rules.extend([f'add element inet campus authorized {{ {ip} . {mac} timeout 20s }}',
                          f'add element inet campus downloads {{ {ip} timeout 20s }}',
                          f'add rule inet campus up ip saddr {ip} ether saddr {mac} counter name c{sid}_up meta mark set {sid} accept',
                          f'add rule inet campus down ip daddr {ip} counter name c{sid}_down meta mark set {sid} accept'])
        # Orphaned named counters retained until controller restart, preserving final samples.
        self.nft('\n'.join(rules)+'\n')
        self.ids.update(desired)
        for old in self.tc_ids-desired:
            for dev in (self.c['lan'],self.c['wan']):
                run('tc','filter','del','dev',dev,'parent','1:','protocol','ip','prio',str(old),optional=True)
                run('tc','class','del','dev',dev,'classid',f'1:{old:x}',optional=True)
        self.tc_ids=desired
        self.policies={k:v for k,v in self.policies.items() if k in desired}
        # Pin the gateway's neighbor cache to validated leases. This reduces gateway-side ARP poisoning.
        current={c['ip']:c['mac'] for c in clients}
        for ip in set(self.pins)-set(current):
            run('ip','neigh','del',ip,'dev',self.c['lan'],optional=True)
        self.pins=current
        return rejected


def main():
    import grp
    if os.geteuid()!=0:
        raise SystemExit('Controller requires root inside the isolated Linux VM')
    c=json.loads(Path('/etc/campus/gateway.json').read_text())
    gateway=Gateway(c)
    gateway.setup()
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(10)
            try:
                data=json.loads(self.rfile.readline(65537))
                op=data.get('op')
                if op=='snapshot' and set(data)=={'op'}:
                    reply=gateway.snapshot()
                elif op=='binding' and set(data)=={'op','ip'}:
                    reply={'mac':gateway.binding(data['ip'])}
                elif op=='reconcile' and set(data)=={'op','clients'}:
                    reply={'rejected': gateway.reconcile(data['clients'])}
                else:
                    raise ValueError('Unsupported operation')
                reply['ok']=True
            except Exception as exc:
                print(f'Controller error: {exc}',file=sys.stderr,flush=True)
                reply={'ok':False,'error':'Gateway policy operation failed; inspect controller journal'}
            self.wfile.write(json.dumps(reply).encode()+b'\n')
    path='/run/campus/controller.sock'
    Path(path).parent.mkdir(mode=0o750,parents=True,exist_ok=True)
    os.chown(Path(path).parent,0,grp.getgrnam('campus').gr_gid)
    Path(path).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(path,Handler) as server:
        os.chown(path,0,grp.getgrnam('campus').gr_gid)
        os.chmod(path,0o660)
        notify_socket = os.environ.get('NOTIFY_SOCKET')
        if notify_socket:
            address = '\0' + notify_socket[1:] if notify_socket.startswith('@') else notify_socket
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
                notify.connect(address)
                notify.sendall(b'READY=1')
        server.serve_forever()


if __name__=='__main__':
    main()
