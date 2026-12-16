#!/usr/bin/env bash
# Install the exact candidate from a disposable local remote. No tag leaves the fixture.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
container=
image=
cleanup() {
    if [[ -n $container ]]; then docker rm -f "$container" >/dev/null; fi
    if [[ -n $image ]]; then docker image rm "$image" >/dev/null; fi
    # Go stores downloaded modules in read-only directories.
    if [[ -d $tmp/go-modules ]]; then chmod -R u+w "$tmp/go-modules"; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
unset VIRTUAL_ENV PYTHONPATH UV_PROJECT_ENVIRONMENT
# Even with a legacy override in the shell, Java must use the verified checkout.
export NANOFAAS_SDK="$tmp/nonexistent"
export UV_TOOL_DIR="$tmp/tools" UV_TOOL_BIN_DIR="$tmp/bin"
git clone --quiet --no-tags --no-local --single-branch "$root" "$tmp/release"
cd "$tmp"
rev=$(git -C release rev-parse HEAD)
version=$(jq -r .version release/catalog.yaml)
git -C release tag "v$version"
git -C release tag "sdks/go/v$version"
NANOFAAS_SDK_GIT=$(python3 -c 'from pathlib import Path; print(Path("release").resolve().as_uri())')
export NANOFAAS_SDK_GIT
uv tool install "git+$NANOFAAS_SDK_GIT@$rev"
cli="$tmp/bin/fn-init"
echo "Testing SDK revision $rev"
mkdir families
"$cli" greet --sdk python -y --out families
printf 'local edit\n' > families/greet/tests/local
"$cli" greet --sdk rust -y --out families
grep -qx 'local edit' families/greet/tests/local
test -f families/greet/python/handler.py
test -f families/greet/rust/src/main.rs

if [[ $# == 0 ]]; then set -- java java-lite python javascript go bash rust; fi
for sdk in "$@"; do
    echo "=== $sdk ==="
    cd "$tmp"
    "$cli" sample --sdk "$sdk" --out "$tmp" -y
    cd "$tmp/sample/$sdk"
    grep -F "$rev" deploy.yaml >/dev/null
    if [[ $sdk == go ]]; then
        # Resolve the canonical Go module and its submodule tag against this release only.
        export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.$NANOFAAS_SDK_GIT.insteadOf"
        export GIT_CONFIG_VALUE_0=https://github.com/Nanofaas/nanofaas-sdks
        export GOPRIVATE=github.com/Nanofaas/nanofaas-sdks GOMODCACHE="$tmp/go-modules"
    fi
    ./prepare.sh
    case "$sdk" in
        java) ./gradlew test bootJar ;;
        java-lite) ./gradlew test installDist ;;
        python) uv run --locked python -m pytest -q ;;
        javascript) npm ci && npm test ;;
        go) go test -mod=readonly ./...; unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0 GOPRIVATE GOMODCACHE ;;
        rust)
            # Changing a lockfile must change the vendor paths copied by Docker.
            test -f ".nanofaas/crates/nanofaas-sdk-$version/Cargo.toml" || {
                echo "Missing versioned vendor directory for nanofaas-sdk $version" >&2
                exit 1
            }
            cargo --config .nanofaas/config.toml test --locked --offline
            ;;
        bash) bash tests/test_handler.sh ;;
        *) exit 2 ;;
    esac
    tag="nanofaas-scaffold-$sdk:$(basename "$tmp" | tr '[:upper:]' '[:lower:]')"
    docker build -t "$tag" .
    image="$tag"
    container=$(docker run -d -p 127.0.0.1::8080 "$image")
    port=$(docker port "$container" 8080/tcp | head -1 | cut -d: -f2)
    for payload in ../payloads/happy-path.json ../payloads/missing-input.json; do
        if ! python3 "$root/scripts/check-invocation.py" "$port" "$payload"; then
            docker logs "$container"
            exit 1
        fi
    done
    docker rm -f "$container" >/dev/null
    container=
    docker image rm "$image" >/dev/null
    image=
    echo "PASS $sdk"
done
