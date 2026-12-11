"""Local resource observation; missing sensors are unknown, never zero."""
import time,threading,shutil
from .network_health import sample_network
from .windows_sensors import storage
from .config import home
class ResourceWorker:
    def __init__(self,store):self.store=store;self.stop_event=threading.Event();self.thread=None
    def start(self):
        self.thread=threading.Thread(target=self.loop,daemon=True,name='fxii-resources');self.thread.start()
    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(2)
    def loop(self):
        import json
        try:import psutil
        except ImportError:return
        psutil.cpu_percent();proc=psutil.Process();proc.cpu_percent()
        sensors={};last_probe=0;previous_net=None
        while not self.stop_event.wait(60):
            try:
                mem=psutil.virtual_memory();disk=shutil.disk_usage(home());net=psutil.net_io_counters()
                x=dict(at=time.time(),cpu_pct=psutil.cpu_percent(),process_cpu_pct=proc.cpu_percent()/max(1,psutil.cpu_count() or 1),ram_pct=mem.percent,process_ram_bytes=proc.memory_info().rss,disk_pct=100*disk.used/disk.total,network_sent=net.bytes_sent,network_received=net.bytes_recv,cpu_temp_c=None,ssd_temp_c=None,fan_rpm=None)
                if time.monotonic()-last_probe>=300 or not sensors:
                    sensors=storage();last_probe=time.monotonic()
                x.update(sensors)
                previous_net,network=sample_network(previous_net,time.monotonic(),net.bytes_sent,net.bytes_recv)
                x.update(network)
                x['processes']={}; top=[]
                for p in psutil.process_iter(['name','memory_info']):
                    name=(p.info['name'] or '').lower()
                    group='MT4' if name in ('terminal.exe','terminal64.exe') else 'Browser' if name in ('chrome.exe','msedge.exe','firefox.exe') else None
                    if mem.percent>=85 and p.info['memory_info']:top.append((p.info['memory_info'].rss,name))
                    if group and p.info['memory_info']:x['processes'][group]=x['processes'].get(group,0)+p.info['memory_info'].rss
                if top:x['high_ram_processes']=[dict(name=name,rss_bytes=rss) for rss,name in sorted(top,reverse=True)[:8]]
                try:
                    temps=psutil.sensors_temperatures()
                    values=[v.current for k,vs in temps.items() if k in ('coretemp','k10temp','cpu_thermal') for v in vs]
                    if values:x['cpu_temp_c']=max(values)
                except (AttributeError,OSError):pass
                with self.store.connect() as db:
                    db.execute('CREATE TABLE IF NOT EXISTS resource_samples(at REAL PRIMARY KEY,data TEXT NOT NULL)')
                    db.execute('INSERT INTO resource_samples VALUES(?,?)',(x['at'],json.dumps(x)))
                    db.execute('DELETE FROM resource_samples WHERE at<?',(x['at']-30*86400,))
                self.store.set('resource_latest_v1',json.dumps(x))
            except Exception:pass

