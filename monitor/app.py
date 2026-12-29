"""InfraFlow: standard-library HTTP health monitoring for the local lab."""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG = logging.getLogger('infraflow')
STATIC = Path(__file__).parent / 'static'
BACKENDS = {f'backend{i}': os.getenv(f'BACKEND_{i}_URL', f'http://backend{i}/healthz') for i in range(1, 4)}
PROXY = os.getenv('PROXY_URL', 'http://nginx/healthz')


def probe(name: str, url: str, expected: set[str], timeout: float = 2) -> dict:
    """Verify both HTTP status and identity; keep failure details bounded."""
    start = time.monotonic()
    status = None
    detail = 'OK'
    healthy = False
    response_id = None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status = response.status
            payload = response.read(128).decode('utf-8', errors='replace').strip()
            if payload in expected and status == 200:
                healthy = True
                response_id = payload.removeprefix('ok ')
            else:
                detail = 'Unexpected status or response identity'
    except urllib.error.HTTPError as exc:
        status = exc.code
        detail = f'HTTP {status}'
        exc.close()
    except (OSError, urllib.error.URLError, ValueError) as exc:
        detail = str(exc)[:160]
    return {'name': name, 'url': url, 'healthy': healthy, 'http_status': status,
            'latency_ms': round((time.monotonic() - start) * 1000, 2),
            'detail': detail, 'response_backend': response_id}


class LinuxMetrics:
    """Read Linux procfs; measurements are from the monitor environment, not each backend."""
    def __init__(self):
        self.previous_cpu = None
        self.previous_net = None

    def collect(self) -> dict:
        result = {'scope': 'Monitor Linux environment (procfs may reflect host-wide CPU/memory)',
                  'cpu_pct': None, 'memory_pct': None, 'memory_used_bytes': None,
                  'memory_total_bytes': None, 'disk_pct': None, 'disk_used_bytes': None,
                  'disk_total_bytes': None, 'rx_bytes_per_sec': None, 'tx_bytes_per_sec': None}
        try:
            fields = Path('/proc/stat').read_text().splitlines()[0].split()[1:9]
            ticks = list(map(int, fields))
            total, idle = sum(ticks), ticks[3] + ticks[4]
            if self.previous_cpu:
                dt = total - self.previous_cpu[0]
                di = idle - self.previous_cpu[1]
                if dt > 0:
                    result['cpu_pct'] = round(max(0, min(100, 100 * (dt - di) / dt)), 1)
            self.previous_cpu = total, idle
        except (OSError, ValueError, IndexError):
            pass
        try:
            mem = {line.split(':')[0]: int(line.split()[1]) * 1024
                   for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith(('MemTotal:', 'MemAvailable:'))}
            total = mem['MemTotal']
            used = total - mem['MemAvailable']
            if total > 0:
                result.update(memory_pct=round(100 * used / total, 1),
                              memory_used_bytes=used, memory_total_bytes=total)
        except (OSError, ValueError, KeyError, IndexError):
            pass
        try:
            total, used, _ = shutil.disk_usage('/')
            result.update(disk_pct=round(100 * used / total, 1), disk_used_bytes=used, disk_total_bytes=total)
        except (OSError, ZeroDivisionError):
            pass
        try:
            rx = tx = 0
            for line in Path('/proc/net/dev').read_text().splitlines()[2:]:
                iface, raw = line.split(':', 1)
                if iface.strip() == 'lo':
                    continue
                numbers = raw.split()
                rx += int(numbers[0]); tx += int(numbers[8])
            now = time.monotonic()
            if self.previous_net:
                old_rx, old_tx, old_time = self.previous_net
                dt = now - old_time
                if dt > 0:
                    result.update(rx_bytes_per_sec=round(max(0, rx - old_rx) / dt, 1),
                                  tx_bytes_per_sec=round(max(0, tx - old_tx) / dt, 1))
            self.previous_net = rx, tx, now
        except (OSError, ValueError, IndexError):
            pass
        return result


class Monitor:
    def __init__(self, interval: float = 5, backends: dict | None = None, proxy_url: str = PROXY):
        self.interval = interval
        self.backends = BACKENDS if backends is None else backends
        self.proxy_url = proxy_url
        self.algorithm = os.getenv('LB_ALGORITHM', 'round-robin')
        self.metrics = LinuxMetrics()
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.history = deque(maxlen=60)
        self.events = deque(maxlen=30)
        self.latest = None
        self.previous = {}
        self.last_update = None

    def poll(self):
        expected = {f'ok {name}' for name in self.backends}
        with ThreadPoolExecutor(max_workers=len(self.backends) + 1) as pool:
            jobs = [pool.submit(probe, name, url, {f'ok {name}'}) for name, url in self.backends.items()]
            proxy_job = pool.submit(probe, 'nginx', self.proxy_url, expected)
            backends = [job.result() for job in jobs]
            proxy = proxy_job.result()
        metrics = self.metrics.collect()
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        with self.lock:
            for check in [proxy, *backends]:
                name, healthy = check['name'], check['healthy']
                if self.previous.get(name) != healthy:
                    state = 'UP' if healthy else 'DOWN'
                    self.events.appendleft({'time': stamp, 'service': name, 'state': state, 'detail': check['detail']})
                    LOG.info('%s %s: %s', name, state, check['detail'])
                self.previous[name] = healthy
            count = sum(check['healthy'] for check in backends)
            state = 'operational' if proxy['healthy'] and count == len(backends) else ('degraded' if proxy['healthy'] else 'unavailable')
            self.history.append({'time': stamp, 'healthy_count': count, 'proxy_ms': proxy['latency_ms'] if proxy['healthy'] else None})
            self.latest = {'state': state, 'timestamp': stamp, 'algorithm': self.algorithm,
                           'interval_seconds': self.interval, 'healthy_count': count, 'total_backends': len(backends),
                           'proxy': proxy, 'backends': backends, 'metrics': metrics}
            self.last_update = time.monotonic()

    def snapshot(self) -> dict:
        with self.lock:
            if self.latest is None:
                return {'state': 'starting', 'interval_seconds': self.interval}
            result = {**self.latest, 'history': list(self.history), 'events': list(self.events)}
            if time.monotonic() - self.last_update > max(15, 3 * self.interval + 5):
                result['state'] = 'stale'
            return result

    def run(self):
        while not self.stop.is_set():
            try:
                self.poll()
            except Exception:
                LOG.exception('Polling failed')
            self.stop.wait(self.interval)


def handler_for(monitor: Monitor):
    class Handler(BaseHTTPRequestHandler):
        def send_content(self, status, data, content_type):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split('?', 1)[0]
            if path == '/api/status':
                self.send_content(200, json.dumps(monitor.snapshot()).encode(), 'application/json; charset=utf-8')
            elif path == '/healthz':
                state = monitor.snapshot()['state']
                self.send_content(503 if state in {'starting', 'stale'} else 200, b'monitor\n', 'text/plain; charset=utf-8')
            else:
                assets = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript')}
                if path in assets:
                    name, kind = assets[path]
                    self.send_content(200, (STATIC / name).read_bytes(), f'{kind}; charset=utf-8')
                else:
                    self.send_content(404, b'Not found\n', 'text/plain; charset=utf-8')

        def log_message(self, fmt, *args):
            LOG.debug(fmt, *args)
    return Handler


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    interval = float(os.getenv('POLL_INTERVAL', '5'))
    if not 1 <= interval <= 60:
        raise ValueError('POLL_INTERVAL must be between 1 and 60 seconds')
    monitor = Monitor(interval)
    thread = threading.Thread(target=monitor.run, daemon=True)
    thread.start()
    server = ThreadingHTTPServer(('0.0.0.0', 9090), handler_for(monitor))
    LOG.info('Dashboard listening on port 9090')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop.set()
        server.server_close()


if __name__ == '__main__':
    main()
