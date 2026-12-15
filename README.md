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
