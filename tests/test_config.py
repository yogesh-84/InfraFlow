import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_identity_pages(self):
        for i in range(1, 4):
            backend = ROOT / 'backends' / f'backend{i}'
            self.assertEqual((backend / 'healthz').read_text().strip(), f'ok backend{i}')
            self.assertIn(f'content="backend{i}"', (backend / 'index.html').read_text())

    def test_proxy_configuration(self):
        config = (ROOT / 'nginx/default.conf.template').read_text()
        for i in range(1, 4):
            self.assertIn(f'server backend{i}:80 resolve weight=${{W{i}}}', config)
        self.assertIn('resolver 127.0.0.11', config)
        self.assertIn('proxy_next_upstream_tries 3', config)
        self.assertIn('${LB_DIRECTIVE}', config)
        self.assertIn('$upstream_addr', config)
        entrypoint = (ROOT / 'nginx/start.sh').read_text()
        self.assertIn('nginx -t', entrypoint)
        self.assertIn("least_conn;", entrypoint)

    def test_compose_only_proxy_and_monitor_exposed(self):
        compose = (ROOT / 'compose.yaml').read_text()
        self.assertEqual(compose.count('    ports:'), 2)
        self.assertIn('internal: true', compose)
        self.assertEqual(compose.count('127.0.0.1:${'), 2)


if __name__ == '__main__':
    unittest.main()
