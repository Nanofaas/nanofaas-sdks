from fn_init.generator import generate_function


def test_rust_prepares_versioned_crates_for_locked_offline_builds(tmp_path):
    project = generate_function("greet", "rust", tmp_path)
    prepare = (project / "prepare.sh").read_text()
    assert "cargo vendor --locked --versioned-dirs .nanofaas/crates" in prepare
    dockerfile = (project / "Dockerfile").read_text()
    assert "COPY .nanofaas/ .nanofaas/" in dockerfile
    assert "cargo --config .nanofaas/config.toml build --locked --offline" in dockerfile
