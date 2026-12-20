# SDK runtime saturation and failure contracts

This contract applies to direct `POST /invoke` calls as well as control-plane dispatches. The
machine-readable cases are in `saturation-wire-corpus.json`; every SDK has a thin adapter test that
parses that one file. P16a freezes the policy and inventory. P16b implements all count/byte limits
and runs each case against every runtime; P17 owns Python physical-work tracking and P18 owns
Java-lite shutdown resources.

## Common wire policy

Completion of a warm invocation is the `POST /invoke` HTTP response, and nothing else: an SDK
runtime never posts a completion callback, and ignores `CALLBACK_URL` and `X-Callback-Url`. The
control plane closes the attempt from that response. Only the one-shot watchdog still reports
through `POST /v1/internal/executions/{id}:complete`.

Admission is fail-fast. A runtime must reserve input and handler count/byte capacity before
starting the handler or making an avoidable large serialized copy. Handler admission saturation
is `429 RUNTIME_HANDLER_SATURATED`. Oversized ingress is `413 RUNTIME_INPUT_TOO_LARGE`. A body
that is not a JSON invocation envelope is `400 INVALID_JSON`, before the handler starts and whether or not the request
carries an execution ID: the body is parsed before the ID is checked. Output discovered after
handler execution is `500 RUNTIME_OUTPUT_TOO_LARGE`: the handler did start and its oversized
output is not retained. A request accepted after stop begins is `503 RUNTIME_STOPPING`, even
when every handler slot is busy; after listener closure, connection refusal is the equivalent
observable outcome. These errors use `{"error":{"code":"...","message":"..."}}`; retryable
admission errors include `Retry-After: 1`.

All waits are finite and configurable. `HANDLER_TIMEOUT` is an attempt-level `504`, not P01's
per-waiter `408`; the control plane then follows its configured retry policy. Across dispatch
retries, `X-Execution-Id` stays stable and `X-Dispatch-Attempt` increments for each new
invocation attempt. SDK runtimes never redispatch; the control plane owns that decision and
caller idempotency.

Every acquired count and byte reservation remains owned until the represented work and retained
payload are physically gone. Release is mandatory on success, error, cancellation and stop.
Timing out an HTTP waiter does not prove a non-cooperative handler stopped. Health remains
independent enough to report while invoke admission is saturated.

The corpus `deadlineMs` values are finite harness deadlines, not production defaults. Ordered
actions use named barriers; P16b/P17/P18 runtime harnesses must implement them with latches,
events, contexts or abort signals. Elapsed sleep is not ordering evidence.

## Runtime execution and failure coverage

The historical P16a inventory is preserved in [ADR 238](../../docs/architecture/adr-238-engine-boundaries.md#historical-p16a-inventory). Its parser-only descriptions are not statements about the current runtimes. The saturation adapters now execute production runtime paths, including handler saturation, stop and restart.

`failure-wire-corpus.json` is a companion to saturation/v4. Its `contractDefinitions` specify
the failure lifecycles, and `config` supplies deadlines, the payload limit and stable execution,
dispatch and trace identities. `finalCounters` requires physical drain. The same validator
validates both documents. Adapters run every case under each `callbackSources` entry (none,
`CALLBACK_URL`, `X-Callback-Url`, both) against a local receiver, and check the HTTP outcome,
zero callback requests and physical resource release. The control plane remains the sole redispatch owner.

### Invocation envelope

A portable invocation sends one JSON object with the function argument in `input`. Optional
`metadata` and `headers` fields are objects with string values. A JSON `null` inside `input`
is distinct from a top-level `null`. A body that is empty or not JSON, or is JSON but not an object, or
has a `metadata` or `headers` that is not an object, returns `400 INVALID_JSON` before the
handler runs, with and without an execution ID: `invocationEnvelope.malformedBodies` covers each
of these. Unknown top-level fields are ignored, so the control plane can add fields, and a missing
`input` reaches the handler as `null`. Whether a
`metadata` or `headers` value that is not a string is accepted, coerced or rejected still
varies by runtime.

| Runtime | Envelope failure | Ingress deadline |
| --- | --- | --- |
| Java | Throwing output getter through InvokeController | Blocking servlet stream through RuntimePayloadLimitFilter; stream released |
| Java-lite | Throwing output getter through InvokeHandler | Real partial TCP upload through HttpServer; fixed-length/chunked regression coverage |
| Python | Unserializable HandlerResponse output | Pending ASGI body stream |
| Go | Unserializable HandlerResponse output | Blocking request body through Runtime.Handler |
| JavaScript | Circular HandlerResponse output | Partial TCP upload with no body completion |
| Rust | Invalid envelope status through production encoding rejection | Pending body through production router |

Rust's public envelope contains only serde_json::Value, so an arbitrary unserializable envelope output cannot be constructed. Its invalid-status case proves the real rejection and drain path; existing typed-output serialization tests cover serialization outside an envelope. No production fault-injection API is introduced.

Known differences are explicit fixture data, validated and applied by the named adapter: Python and JavaScript classify output encoding exceptions as `RUNTIME_OUTPUT_TOO_LARGE`; Java-lite classifies its normalization exception as `HANDLER_ERROR`; JavaScript uses `RUNTIME_BODY_TIMEOUT` for ingress. These are preserved public behaviors, not claims of cross-runtime code equality. Reclassification requires a separate compatibility change.

Java-lite reads and parses on a bounded virtual reader thread. At the body deadline it flushes the canonical 408 response with `Connection: close`, then interrupts the reader to close the blocked JDK SocketChannel. The admission reservation remains held until that physical reader returns. Real TCP tests cover fixed-length and chunked uploads with empty, partial and complete JSON in unfinished HTTP bodies, repeated timeouts, closed connections and a healthy subsequent invocation. The shared failure adapter now executes the real TCP ingress case.

The failure corpus gives a complete upload 150 ms for scheduling and decoding
on a cold runtime. A deliberately incomplete upload must still time out, release
its resources and allow the follow-up request within the 3 s harness deadline.
These values apply only to the fixture.

Run schema/mutation tests with `python -m pytest runtime-contract`; runtime tests run with each SDK's normal test command. Java and Java-lite use SharedFailureWireCorpusTest; Python test_failure_wire_corpus.py; Go TestSharedFailureWireCorpus; JavaScript runtime-failure-corpus.test.ts; Rust failure_corpus_tests. Resources without a corresponding SDK aggregate counter are checked through their owner (handler reservations or closed ingress stream), not invented gauges.

### Deployment settings and observability

Use `NANOFAAS_BODY_READ_TIMEOUT` and `NANOFAAS_SHUTDOWN_TIMEOUT` in milliseconds.
The JVM and JavaScript runtimes ignore names with an extra `_MS` suffix.
The Spring body timeout property is `nanofaas.body.read.timeout`.
Configure an explicit value when a deployment requires the same deadline across
runtimes. For Java Lite, the builder takes precedence over `PORT` and
`NANOFAAS_SHUTDOWN_TIMEOUT`.
The defaults are port 8080 and a shutdown budget of five seconds. JavaScript runtime options
take precedence over environment settings.

Python serializes plain handler output directly, including strings, numbers, booleans
and JSON null. Return a dictionary explicitly to expose a `result` field. A
`HandlerResponse` carries a status and headers alongside the same JSON output.

### Handler identity and context propagation

| SDK | Where to read the execution and trace IDs | How to retain context |
| --- | --- | --- |
| Java and Java Lite | `FunctionContext.getExecutionId()` and `getTraceId()` | Both use SLF4J MDC. Copy the context when moving work to another thread and restore the previous context afterwards. |
| Go | `nanofaas.ExecutionIDFromContext(ctx)` and `TraceIDFromContext(ctx)` | Pass the received `context.Context` through the call chain. Creating a new `context.Background()` loses both IDs. |
| Python | `nanofaas.sdk.context.get_execution_id()` and `get_trace_id()` | Context variables follow asyncio tasks. Use `asyncio.to_thread` to propagate them to a worker thread. |
| JavaScript | `ctx.executionId` and `ctx.traceId` | Pass the handler context to asynchronous work. |
| Rust | `Context::execution_id()` and `Context::trace_id()` | Pass the context to helpers. Use its blocking-work helper to retain the tracing span. |
| Bash via warm watchdog | `EXECUTION_ID` and `TRACE_ID` | Each invocation gets its own child environment. An absent trace ID is an empty string. |

Handler selection by name is available in Java Spring, Go, JavaScript and Rust.
Java Lite and Python register one handler per runtime. Python imports
`HANDLER_MODULE` during startup and requires a registered handler before serving.
Python handlers receive the `input` value directly. Read the other envelope fields
with `nanofaas.sdk.context.get_metadata()` and `get_headers()`.
Java Lite resolves `X-Trace-Id` before `TRACE_ID` for the handler.

Rust exposes `/runtime/status` and `/runtime/executions/{executionId}` for qualified one-shot
execution. Runtimes without these endpoints cannot provide the occupancy proof required by
the Rust control plane. Extending that protocol requires tracking physical release per
execution and dispatch attempt, in addition to the aggregate counters verified here.

## Shared logging contract

Structured logging uses [logging schema v1](logging-schema.json) and a shared cross-language corpus. Each event is one UTF-8 JSON line with `schemaVersion`, UTC `timestamp`, uppercase `level`, `service`, `logger`, and `message`. Invocation fields `executionId`, `traceId`, `functionName`, and positive `attempt` are optional and omitted when unavailable. Application fields belong under `attributes`; they cannot overwrite runtime correlation.

`NANOFAAS_LOG_FORMAT=json|text` selects the application format (default text); `NANOFAAS_LOG_SERVICE` optionally selects its service name. SDK embedding does not automatically replace the host logger. Python JSON output migrates `execution_id`/`trace_id` to the canonical camelCase names. Modules in one process share its backend; independent executables configure their own logging. No runtime sends directly to the log backend.
