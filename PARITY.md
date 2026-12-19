# Compatibility with Axum

[Reference source](https://github.com/tokio-rs/axum/tree/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src) · [Upstream tests](https://github.com/tokio-rs/axum/tree/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/routing/tests) · [Build and test](README.md#build-and-test)

## Signal-driven shutdown

Compared the [shutdown example](examples/shutdown/main.rt) with Axum's
`with_graceful_shutdown` using SIGINT and SIGTERM with 0, 1, 4 and 8
active requests each. Both completed 26 responses and closed eight idle
clients across eight server lifetimes. The example uses Rokio's Linux
signal driver and drains HTTP/1 connections.

## HTTP workflows

| Workflow | Raxum checks |
| --- | --- |
| Combine routes, methods, partial segments and nested services | [Routing](tests/main.rt), [partial segments](tests/partial.rt), [services](integration/services.rt) |
| Extract paths, query strings, forms, multipart and JSON | [Typed extractors and custom errors](tests/json.rt), [multipart](tests/multipart.rt) |
| Apply stateful middleware, extensions and per-route limits | [Middleware](integration/around.rt), [extensions](integration/extensions.rt), [body limits](integration/limits.rt) |
| Stream HTTP bodies and events on Rokio | [Body](integration/body.rt), [events](integration/events.rt), [PostgreSQL notifications](integration/notifications.rt) |

For the common handler workflow, start with [hello](examples/hello/main.rt).
The optional JSON adapter uses Ravel. The notification example additionally
requires Rokio Postgres and a trusted disposable database.

## Typed handlers

The [dispatcher](src/handler.rt) follows Axum's
[argument extraction loop](https://github.com/tokio-rs/axum/blob/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/handler/mod.rs#L221).
The [handler suite](integration/handlers.rt) covers state projection,
typed paths and queries, JSON and form bodies, custom rejection,
optional and captured errors, borrowed arguments, 16 inputs and
cancellation through async middleware. Across 948 requests to equivalent
routers, HTTP status and successful response bytes matched Axum.
The README handler also served 25 live requests on Rokio, alternating
valid JSON, malformed inputs and successful follow-up requests.
Compiler checks rejected early and duplicate body readers, an unsupported
argument and a 17th argument.

## Query strings and forms

The [typed extractor tests](tests/json.rt) use Ravel sequences for
multi-value fields and ordered pairs. Against the pinned Axum
[Query](https://github.com/tokio-rs/axum/blob/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/extract/query.rs)
and [Form](https://github.com/tokio-rs/axum/blob/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/form.rs)
implementations with serde_html_form 0.4.2, 754 inputs across nine
schemas produced 13,572 identical query and POST outcomes. Comparisons
covered HTTP status and successful form response bytes, including
duplicate names, malformed UTF-8 and optional list items. Error body
text was outside this comparison.

A second matrix used `try_from_uri_detailed` and
`from_request_detailed` across six integer, text and sequence schemas.
All 14,544 outcomes matched on status and, for failures, complete
rejection text for Query and GET, HEAD and POST Form. The
[rejection tests](tests/json.rt) check field names, indices, overflow,
the original Ravel cause, body limits and media type failures.

## Nested services

Compared 444 requests with Axum's `Router::oneshot` for explicit root
services, slash routes, captured prefixes, query strings and nested
fallbacks. All status and body comparisons passed, including HEAD
suppression on path fallbacks. [Request tests](tests/metadata.rt) check
template ownership and clearing stale matches. [Service tests](integration/services.rt)
check URI visibility before and after middleware. Missing metadata uses
the upstream 500 status with Raxum's shared error representation.

## WebSocket checks

Compared with [Axum ws](https://github.com/tokio-rs/axum/blob/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/extract/ws.rs)
using a loopback echo handler with the same limits. Both servers handled
256 upgrades with binary frames, interleaved ping, fragmented UTF-8 and
close. Both rejected five invalid upgrades and twelve invalid messages.
See the [wire tests](tests/ws.rt) and [Rokio cancellation tests](integration/ws.rt).

The [routed example](examples/ws-router/main.rt) also passed the frame
and rejection cases. With Axum and Raxum serving HTTP and WebSockets
together, both passed 96 mixed exchanges, five rejected upgrades followed
by HTTP reuse, 24 concurrent callbacks with a health check and a 64-byte
room message limit. [Handoff tests](integration/routed_ws.rt) cover
middleware replacement, altered headers, mismatched sockets and failed
flushes. Both implementations preserve the final typed extension when
a response tuple repeats the same type across a header entry.

## Path extraction

The [path extractor](https://github.com/tokio-rs/axum/tree/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/extract/path)
and the Ravel adapter agreed on HTTP status and rejection body bytes
in 6,084 cases across 507 URLs. Targets included integers, booleans,
characters, unit, optional extraction, a named struct, a tuple, lists
and ordered name/value pairs. Inputs included invalid UTF-8, literal
plus signs, percent escapes, 128-byte captures and incorrect counts.
The [extractor tests](tests/json.rt) also check decoded pair values,
error metadata and the underlying UTF-8 offset. The [handler tests](integration/handlers.rt)
include optional capture extraction and custom rejection handling.

[Subprotocol negotiation](tests/ws.rt) follows
[Axum's upgrade API](https://github.com/tokio-rs/axum/blob/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/extract/ws.rs#L290).
Compared 514 live HTTP/1.1 upgrades. Both servers reported identical
sorted offers and response protocol headers, including repeated headers,
empty list elements, shared prefixes, a 128-byte name and replacement
of a manual selection by a server preference list.

## HTTP/2

Compared the [HTTP/2 fixture](http2/tests.rt) with Axum using a Node
HTTP/2 client. Across four connections each server completed 344 responses.
A fast request finished before a simultaneous slow request. Checks covered
HEAD, missing routes, rejected methods, an oversized POST, a reset followed
by connection reuse and batches of eight binary echoes with repeated headers.
Compared status and payload except for the 413 response, where only the
status was checked. Both servers also accepted new connections after
malformed client prefaces.

## Remaining differences

* Path capture names and decoded values fit 128 bytes each. The path
  document holds 4096 bytes. Custom types and unsupported nested shapes
  can return a generic rejection or a different status. Aliases and
  several invalid fields can change which key appears in a diagnostic.
  Floating point parsing follows Ravel's numeric grammar.

* Routing uses bounded route tables. Automatic argument extraction uses
  a dispatcher with explicit IDs and argument counts. Extractors run
  synchronously on buffered requests. General Tower service composition
  and Rust procedural macros are unavailable.
* The default Rokio adapter supports HTTP/1.x. The optional
  [HTTP/2 adapter](http2/README.md) accepts prior-knowledge connections.
  Built-in TLS and automatic protocol selection are unavailable. The buffered request path still has a
  4096-byte ceiling even with the extractor limit disabled. Use the
  streaming API for larger transfers.
* HTTP/1.1 WebSocket callbacks take a function and optional owned context.
  There is no failure callback, compression, split sink or write buffer
  tuning. Pending callbacks consume one of eight response extension slots. Protocol offers fit 128 bytes.
  Manual selections must be nonempty HTTP tokens. Axum accepts general
  header values. Frames
  and messages fit 4096 bytes. Close uses a raw validated payload.
  The handshake requires a canonical 16-byte nonce in base64 and rejects
  duplicate keys, versions and upgrade headers. Axum accepts arbitrary
  key bytes. Framing failures terminate the stream without a close reply.
* JSON syntax rejections include a diagnostic, line and byte column.
  Schema errors use shorter messages and include only short ASCII
  paths. Typed forms and queries support flat records, repeated fields
  and ordered pairs. Diagnostics omit submitted values for invalid
  booleans and characters. Long names, custom decoders, aliases and
  the order of multiple failures can differ from Axum.

## Reproducing the checks

Follow the README for the manifests and any fixtures. The linked Rattle tests
exercise this port. The Rust links identify the reference behavior. The
self-hosted compiler's `--unproved` mode compiles these tests without
verifying source contracts. Run the resulting programs to check behavior.
