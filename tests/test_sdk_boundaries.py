"""Architectural checks that also run without Gradle or Docker."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SdkBoundaries(unittest.TestCase):
    def test_api(self):
        for lib, expected in {
            'invocation-api': {'InvocationRequest', 'ErrorInfo', 'ResponseHeaderPolicy'},
            'handler-api': {'FunctionHandler', 'HandlerResponse'},
        }.items():
            root = ROOT / 'libraries/java' / lib
            sources = list((root / 'src/main').rglob('*.java'))
            self.assertEqual({p.stem for p in sources}, expected)
            text = (root / 'build.gradle').read_text() + ''.join(p.read_text() for p in sources)
            for forbidden in ('spring', 'logback', 'FunctionSpec', 'RawJson', ':common'):
                self.assertNotIn(forbidden, text)

    def test_sdk(self):
        for sdk in ('java', 'java-lite'):
            root = ROOT / 'sdks' / sdk
            build = (root / 'build.gradle').read_text()
            for project in (':common', ':control-plane', ':execution-runtime'):
                self.assertNotIn(project, build)
            self.assertIn(':handler-api', build)
            for file in (root / 'src').rglob('*.java'):
                self.assertNotIn('nanofaas.controlplane.', file.read_text(), str(file))

    def test_java_template(self):
        templates = ROOT / 'sdks/java/templates'
        image = (templates / 'Dockerfile.tmpl').read_text()
        self.assertIn('eclipse-temurin:25-jdk', image)
        self.assertIn('jlink', image)
        self.assertIn('gcr.io/distroless/base-debian13:nonroot', image)
        self.assertNotIn("'BP_NATIVE_IMAGE': 'true'", (templates / 'build.gradle.tmpl').read_text())

    def test_java_runtime(self):
        self.assertIn("org.graalvm.buildtools.native", (ROOT / 'sdks/java/build.gradle').read_text())
