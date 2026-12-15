"""Include the SDK-owned templates and the wrapper in the installed command."""
import json
from pathlib import Path
import shutil

from setuptools import setup
from setuptools.command.build_py import build_py

catalog = json.loads(Path("catalog.yaml").read_text())


class BuildTemplates(build_py):
    def run(self):
        super().run()
        target = Path(self.build_lib) / "fn_init" / "assets"
        # setuptools reuses build_lib between wheels. Mirror only current assets.
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        for sdk, row in catalog["entries"].items():
            templates = Path(row["path"]) / "templates"
            for item in templates.rglob("*.tmpl"):
                dest = target / sdk / item.relative_to(templates)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item, dest)
        for file in ("gradlew", "gradlew.bat", "gradle/wrapper/gradle-wrapper.jar",
                     "gradle/wrapper/gradle-wrapper.properties"):
            dest = target / "wrapper" / file
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dest)


setup(version=catalog["version"], cmdclass={"build_py": BuildTemplates})
