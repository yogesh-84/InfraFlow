"""Exercise the monitor against actual local HTTP servers (no Docker required)."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest
import urllib.error
import urllib.request

from monitor.app import Monitor, LinuxMetrics, handler_for, probe
from scripts.benchmark import benchmark


@contextmanager
def serve(handler):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown(); server.server_close(); worker.join()


def fake_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(state['status']); self.end_headers()
            self.wfile.write(state['body'].encode())
        def log_message(self, *_):
            pass
    return Handler


class MonitorTests(unittest.TestCase):
    def test_health_check_identity_and_status(self):
        state = {'status': 200, 'body': 'ok backend1\n'}
        with serve(fake_handler(state)) as addr:
            result = probe('backend1', addr, {'ok backend1'})
            self.assertTrue(result['healthy'])
            self.assertEqual(result['response_backend'], 'backend1')
            self.assertGreaterEqual(result['latency_ms'], 0)
            state['body'] = 'wrong backend'
            self.assertFalse(probe('backend1', addr, {'ok backend1'})['healthy'])
            state['status'] = 503
            result = probe('backend1', addr, {'ok backend1'})
            self.assertFalse(result['healthy']); self.assertEqual(result['http_status'], 503)

    def test_monitor_transitions_and_history(self):
        b1 = {'status': 200, 'body': 'ok backend1'}
        b2 = {'status': 200, 'body': 'ok backend2'}
        with serve(fake_handler(b1)) as u1, serve(fake_handler(b2)) as u2:
            monitor = Monitor(backends={'backend1': u1, 'backend2': u2}, proxy_url=u1)
            self.assertEqual(monitor.snapshot()['state'], 'starting')
            monitor.poll(); self.assertEqual(monitor.snapshot()['state'], 'operational')
            b2['status'] = 503
            monitor.poll(); snapshot = monitor.snapshot()
            self.assertEqual(snapshot['state'], 'degraded'); self.assertEqual(snapshot['healthy_count'], 1)
            self.assertEqual(snapshot['events'][0]['service'], 'backend2')
            self.assertEqual(snapshot['events'][0]['state'], 'DOWN')
            b1['status'] = 503
            monitor.poll(); self.assertEqual(monitor.snapshot()['state'], 'unavailable')
            b1['status'] = b2['status'] = 200
            monitor.poll(); snapshot = monitor.snapshot()
            self.assertEqual(snapshot['state'], 'operational')
            self.assertEqual(len(snapshot['history']), 4)
            self.assertEqual(snapshot['history'][2]['proxy_ms'], None)
            self.assertEqual(snapshot['events'][0]['state'], 'UP')
            monitor.last_update -= 100
            self.assertEqual(monitor.snapshot()['state'], 'stale')

    def test_http_api_and_dashboard(self):
        monitor = Monitor(backends={}, proxy_url='http://127.0.0.1:1')
        with serve(handler_for(monitor)) as addr:
            with urllib.request.urlopen(addr + '/api/status') as response:
                self.assertEqual(json.load(response)['state'], 'starting')
                self.assertIn('no-store', response.headers['Cache-Control'])
            with urllib.request.urlopen(addr) as response:
                self.assertIn(b'InfraFlow', response.read())
                self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
            for path in ['/app.js', '/style.css']:
                with urllib.request.urlopen(addr + path) as response:
                    self.assertTrue(response.read())
            for path, status in [('/healthz', 503), ('/../app.py', 404), ('/nonexistent', 404)]:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(addr + path)
                self.assertEqual(ctx.exception.code, status)

    def test_metrics_schema(self):
        metrics = LinuxMetrics()
        first = metrics.collect()
        second = metrics.collect()
        self.assertIsNone(first['cpu_pct'])
        self.assertIsNone(first['rx_bytes_per_sec'])
        for name in ('cpu_pct','memory_pct','disk_pct'):
            if second[name] is not None:
                self.assertTrue(0 <= second[name] <= 100)
        self.assertIn('scope', second)

    def test_benchmark_success_and_failure(self):
        state = {'status': 200, 'body': 'ok backend1'}
        with serve(fake_handler(state)) as addr:
            report = benchmark(addr, 8, 2)
            self.assertEqual(report['success'], 8)
            self.assertEqual(report['backend_distribution']['backend1'], 8)
            self.assertEqual(report['errors'], 0)
            self.assertGreaterEqual(report['p95_success_latency_ms'], 0)
            state['status'] = 503
            report = benchmark(addr, 4, 2)
            self.assertEqual(report['errors'], 4)
            self.assertIsNone(report['mean_success_latency_ms'])


if __name__ == '__main__':
    unittest.main()
