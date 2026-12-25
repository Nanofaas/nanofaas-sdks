# NanoFaaS SDKs

The catalog lists the Java, Java Lite, Go, Python, JavaScript and Rust SDKs.
Bash uses the exec runtime in `runtimes/watchdog`. The shared protocol examples
and checks live in [runtime-contract](runtime-contract/README.md).

Run `./gradlew check` with JDK 25, Python 3.12+, uv, Go 1.26+, Node 24+,
npm and stable Rust. This runs the native test commands and Java test suites.
Use `./gradlew :sdk-java:test` or `./gradlew :sdk-java-lite:test` for a single
Java runtime. To exercise a plugin candidate add
`-PnanofaasPluginDir=/absolute/path/to/plugin`. The checkout builds independently.

Gradle composite consumers include this build and use group `io.github.nanofaas`
with `sdk-java` or `sdk-java-lite`. The server can consume the small
`invocation-api` alone. `handler-api` adds handler types and `logging-runtime`
contains the logging implementation. See [migration notes](MIGRATION.md).

## Generate a function

Once a release exists, install the generator at its full Git commit. Git and
uv must be on PATH. The tool packages its own templates and Gradle wrapper.

```sh
uv tool install "git+https://github.com/Nanofaas/nanofaas-sdks@${SDK_SHA}"
fn-init greet --sdk python --out ./functions --yes
fn-init greet --sdk rust --out ./functions --yes
cd functions/greet/python
./prepare.sh
uv run --locked python -m pytest
docker build -t nanofaas/python-greet:latest .
```

Without arguments, `fn-init` starts the wizard. `--lang` aliases `--sdk`.
Use `--vscode` to include editor files when available. The parent defaults to
the current directory. Each family owns its `function.yaml`, `tests/` and
`payloads/`. Adding a runtime preserves existing files. An occupied runtime
directory is an error. The implementation owns `deploy.yaml` and its build
context. Run the printed commands from that directory before deploying.

For bundled templates the generator resolves the catalog version's Git tag
`vX.Y.Z` and records its commit in `sdkSource`. The Go submodule tag
`sdks/go/vX.Y.Z` must resolve to the same commit. Set `NANOFAAS_SDK_GIT`
to an explicit HTTPS or file URI to test a tagged mirror. Go also requires
the canonical module to resolve to that mirror. A missing tag stops generation.

Use `--sdk-root DIR` to select an existing catalog or a single SDK directory.
A standalone `sdk.yaml` needs schemaVersion 1, id, runtime, version and a
relative templates directory. A catalog supplies the version for its entries.
Files ending in `.tmpl` are rendered without running commands. Templates
using `{{SDK_GIT}}` or `{{SDK_REV}}` require a Git checkout at DIR. These
produce a local file URI and pin HEAD. Commit SDK changes before generation.
A fork must provide templates with its own native dependency coordinates.
Inspect third-party files before running any generated build or script.

## Upgrading to 0.25.1

No code change is needed. When a Java Lite function stops, it now answers the
calls in flight. A warm STDIO or FILE call gets time to finish, then its process
group is ended. Both wait for `NANOFAAS_SHUTDOWN_TIMEOUT` milliseconds, 5000 by
default. Raise it for longer calls, and keep the container's stop grace period
above it. Regenerate the consumer lockfiles from the new SDK and Go tags together.

## Upgrading to 0.25.0

Use `NANOFAAS_BODY_READ_TIMEOUT` and `NANOFAAS_SHUTDOWN_TIMEOUT` in
milliseconds. Remove environment aliases ending in `_MS`. Spring applications
should use `nanofaas.body.read.timeout` for the request body timeout.
Python applications must register a handler during module import or startup
fails. Regenerate the consumer lockfiles from the new SDK and Go tags together.

## Verify the release candidate locally

Run `bash scripts/test-scaffolds.sh` with Docker, jq and the toolchains above.
It clones **HEAD** into a temporary local repository, creates both tags there,
installs by SHA, builds each generated function and checks the success and
validation responses on loopback. Pass specific SDK IDs to narrow the run.
No remote release or control plane is required.

For the Rust cache regression, run `bash scripts/test-scaffolds.sh --rust-lock-switch`.
It builds the same generated project twice with one Docker builder, first with
serde_json 1.0.157 and then 1.0.154. Each build runs the generated preparation
script and checks the lockfile and versioned crate inside the build stage.

## Release the SDK catalog and Go module

The SDK workflow runs for pull requests and pushes to `main`. Neither release
tag starts another build. Release from the official GitHub checkout using Git,
Python 3.12+ and a GitHub CLI login with read access to Actions.

1. Merge the version update. Wait for the SDK catalog workflow on `main`.
2. Check out the exact commit and inspect the preview. The version comes from
   the committed `catalog.yaml`. Use the full 40-character commit ID.

   ```sh
   git fetch origin main
   git switch --detach origin/main
   sha=$(git rev-parse HEAD)
   python3 -m scripts.release X.Y.Z "$sha"
   ```

3. After reviewing the version and commit, explicitly publish both tags.

   ```sh
   python3 -m scripts.release X.Y.Z "$sha" --push
   ```

The command checks the official `origin` push URL, the latest `ci.yml` push
run for this SHA on `main`, the current remote branch tip and both remote
tag names. It creates `vX.Y.Z` and `sdks/go/vX.Y.Z` directly from the SHA
with one atomic Git push and verifies both remote refs. It never replaces
existing tags or updates local tags. A server without atomic push support
fails the release. If verification fails after the push, inspect both refs
before retrying. This is a local release procedure, so protect both tag
patterns on GitHub to restrict direct pushes.
