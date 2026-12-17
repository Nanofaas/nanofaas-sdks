import json
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDKS = {'java', 'java-lite', 'go', 'python', 'rust', 'javascript', 'bash'}


class CatalogTest(unittest.TestCase):
    def setUp(self):
        path = ROOT / 'catalog.yaml'
        self.assertTrue(path.is_file())
        self.catalog = json.loads(path.read_text())
        self.version = self.catalog['version']

    def test_catalog(self):
        self.assertEqual(self.catalog['schemaVersion'], 1)
        self.assertEqual(set(self.catalog['entries']), SDKS)
        for sdk, row in self.catalog['entries'].items():
            base = ROOT / row['path']
            descriptor = json.loads((base / 'sdk.yaml').read_text())
            self.assertEqual(descriptor['id'], sdk)
            self.assertEqual(descriptor['schemaVersion'], 1)
            self.assertEqual(descriptor['runtime'], 'exec' if sdk == 'bash' else sdk)
            self.assertEqual(descriptor['templates'], 'templates')
            self.assertEqual(base.parent.name, 'runtimes' if sdk == 'bash' else 'sdks')

    def test_exec(self):
        base = ROOT / self.catalog['entries']['bash']['path']
        self.assertEqual(base, ROOT / 'runtimes/watchdog')
        self.assertTrue((base / 'src/main.rs').is_file())
        runtime = (base / 'Dockerfile').read_text().split('FROM scratch')[-1]
        self.assertIn('LABEL org.opencontainers.image.source="https://github.com/Nanofaas/nanofaas-sdks"',
                      runtime.splitlines())

    def test_independent(self):
        self.assertRegex(self.version, r'^\d+\.\d+\.\d+$')
        for path in ('sdks/rust', 'runtimes/watchdog'):
            package = tomllib.loads((ROOT / path / 'Cargo.toml').read_text())['package']
            self.assertEqual(package['version'], self.version)
        for name in ('package.json', 'package-lock.json'):
            self.assertEqual(json.loads((ROOT / 'sdks/javascript' / name).read_text())['version'], self.version)
        self.assertEqual(tomllib.loads((ROOT / 'sdks/python/pyproject.toml').read_text())['project']['version'], self.version)
        self.assertEqual((ROOT / 'sdks/go/go.mod').read_text().splitlines()[0],
                         'module github.com/Nanofaas/nanofaas-sdks/sdks/go')
        for path in ROOT.rglob('build.gradle'):
            if set(path.parts) & {'build', '.gradle', '.venv', 'target', 'node_modules'}:
                continue
            self.assertNotRegex(path.read_text(), r':(common|control-plane|execution-runtime)\b')
