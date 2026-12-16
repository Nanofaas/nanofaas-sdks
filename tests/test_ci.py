import unittest
from pathlib import Path

from scripts import ci


class SelectionTest(unittest.TestCase):
    def test_scoped(self):
        for sdk, path in ci.ENTRIES.items():
            self.assertEqual(ci.select([path + "/templates/example"]), {sdk})
        self.assertEqual(ci.select(["sdks/go/x", "sdks/python/x"]), {"go", "python"})
        self.assertEqual(ci.select(["libraries/java/invocation-api/src/Type.java"]), {"java", "java-lite"})
        self.assertEqual(ci.select(["README.md"]), set())

    def test_shared_and_missing_base(self):
        for inputs in [None, [], ["catalog.yaml"], ["tools/fn-init/template.py"],
                       ["runtime-contract/shared.json"], ["sdks/removed/src/file"]]:
            self.assertEqual(ci.select(inputs), set(ci.ENTRIES))

    def test_commands(self):
        self.assertEqual(ci.commands(set()), [])
        tasks, smoke = ci.commands({"java-lite"})
        self.assertIn(":sdk-java-lite:check", tasks)
        self.assertNotIn(":sdk-java:check", tasks)
        self.assertEqual(smoke, ["bash", "scripts/test-scaffolds.sh", "java-lite"])
        self.assertEqual(ci.commands(set(ci.ENTRIES)), [
            ["./gradlew", "check"], ["bash", "scripts/test-scaffolds.sh"]])

    def test_tag(self):
        workflow = Path(".github/workflows/ci.yml").read_text()
        self.assertIn("tags: ['v*']", workflow)
        self.assertIn("python3 -m scripts.ci", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("docker push", workflow)
