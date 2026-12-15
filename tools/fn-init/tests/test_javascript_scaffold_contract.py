import json

from fn_init.generator import generate_function


def test_javascript_uses_compiled_sdk_archive(tmp_path):
    target = generate_function("greet", "javascript", tmp_path)
    package = json.loads((target / "package.json").read_text())
    assert package["engines"]["node"] == ">=24"
    assert package["dependencies"]["nanofaas-function-sdk"] == "file:sdk.tgz"
    assert (target / "src/index.ts").is_file()
    assert (target / "test/handler.test.ts").is_file()
    image = (target / "Dockerfile").read_text()
    assert "icu-data-full" in image
    assert "../../../" not in image
