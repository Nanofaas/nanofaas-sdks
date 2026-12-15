# SDK catalog extraction

The source is NanoFaaS Java commit `3980a58243153c386fe050025bd9e6049dea5a9e`
based on `16956030548f194da44d7b9b6943683d7e9b051b`. Filtering a single-branch
clone with git-filter-repo retained 285 commits through `da9f363`. The filtered
history has new commit IDs. The source checkout keeps its original history.

| Source | Destination |
| --- | --- |
| sdks/{java,java-lite,go,javascript,python,rust} | unchanged |
| sdks/runtime-contract | runtime-contract |
| shared/java/logging-runtime | libraries/java/logging-runtime |
| libraries/java/{invocation-api,handler-api} | unchanged |
| runtimes/watchdog | unchanged, selected as bash with runtime exec |
| tools/fn-init | generator and tests, templates move to each SDK |
| LICENSE, gradlew, gradlew.bat, gradle/wrapper | unchanged |

The Java dispatcher test stays in the source repository under `integration/java`.
The Python tests for json-transform and word-stats load real handlers.
They remain in the original repository pending the function catalog migration.
Existing consumers stay on their previous sources until their migration is tested.

## Release procedure

Use the version in `catalog.yaml` for all official packages. Both `vX.Y.Z`
and `sdks/go/vX.Y.Z` must resolve to the same commit when publishing. The Go
module is `github.com/Nanofaas/nanofaas-sdks/sdks/go`. A local test tag alone
does not publish an SDK. Before adopting a revision, run the catalog tests
and record the verified Git revision in the consuming project.
