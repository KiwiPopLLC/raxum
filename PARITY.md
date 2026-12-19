# Compatibility with Axum

[Reference source](https://github.com/tokio-rs/axum/tree/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src) · [Upstream tests](https://github.com/tokio-rs/axum/tree/b04b2988591c79793d964ebdac2b50e88eccc648/axum/src/routing/tests) · [Build and test](README.md#build-and-test)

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

## Remaining differences

* Routing uses bounded route tables, explicit matches and Rattle service
  callbacks. Rust's automatic handler argument extraction, general Tower
  service composition and procedural macros do not carry over directly.
* The Rokio adapter supports HTTP/1.x. HTTP/2, WebSocket upgrades and
  built-in TLS are unavailable. The buffered request path still has a
  4096-byte ceiling even with the extractor limit disabled. Use the
  streaming API for larger transfers.
* JSON rejections expose a status and reusable body text. Codec messages
  can differ from Axum's Serde paths and line numbers. Typed form and
  query extraction are limited to the documented flat data shapes.

## Reproducing the checks

Follow the README for the manifests and any fixtures. The linked Rattle tests
exercise this port. The Rust links identify the reference behavior. The
self-hosted compiler's `--unproved` mode compiles these tests without
verifying source contracts. Run the resulting programs to check behavior.
