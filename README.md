# Raxum

Raxum is an experimental HTTP router for [Rattle](https://github.com/anthropics/rattle).
The [hello example](examples/hello/main.rt) runs two asynchronous workers on
[Rokio](https://github.com/KiwiPopLLC/rokio) and uses
[Ravel JSON](https://github.com/KiwiPopLLC/ravel-json) to escape a greeting.

```http
GET /hello/Kiwi HTTP/1.1
Host: localhost
```

Returns `{"message":"Hello, Kiwi!"}` with status 200. Unknown paths return
404. A method mismatch returns 405 with an Allow header for the chosen path.

## Routing

```rust
use raxum::Router;
use raxum::routing::{get, post};

let app = Router::new()
    .route(b"/hello/{name}", get(1))
    .route(b"/hello", get(2).post(3))
    .route(b"/body", post(4));
```

Check `app.validate()` before serving. Use `app.recognize(&request)` and match
the resulting `handler` ID to call an async function. Explicit `u16` IDs let
handlers keep distinct Rattle future types. The [example](examples/hello/main.rt)
shows the whole dispatch loop with optional JSON.

- Combine `get`, `head`, `post`, `put`, `patch`, `delete`, `options`, `trace`
  and `any` on a single path. GET supplies a default HEAD handler.
  Call `response.for_request(&request)` to omit the HEAD body.
- Static segments take precedence over `{name}`, then a final nonempty
  `{*tail}`. The router chooses the path before the method. Retrieve named
  captures with `matched.path(b"name")`. Escaped slashes decode after matching.
- `merge` combines routers. `nest` prefixes child routes and maps a child
  root to the prefix itself. Nested routers use the parent's fallback.
  Configure `fallback` and `method_not_allowed_fallback` at the top level.
  Duplicate methods, ambiguous captures, invalid patterns, nested custom
  fallbacks and capacity errors fail validation.
- The inline table holds 16 distinct paths, 128 bytes and 30 segments per
  pattern. Unmatched paths and methods have separate errors. A failed builder
  retains its first error and refuses dispatch.

## Requests and responses

`Request::push` consumes borrowed chunks until a complete head and declared
body arrive. The request exposes `method()`, case-insensitive `header`, `query`,
`form` and binary `body` access. A query or form lookup returns the first
matching field. URL decoding treats a plus as a space for query strings and
forms. Each extracted `Param` owns up to 128 bytes and can be compared with
`is` or converted using the checked decimal `as_u32`. The original
`request.get(prefix)` helper still matches one segment.

Use `Response::text`, `html`, `json`, a redirect from `response::Redirect` or
`Response::builder().status(201).header(b"X-Mode", b"echo").body(b"ok", 2)`.
The builder supplies framing. Invalid field names, control characters,
reserved framing headers and overflow produce a 500 response.
`response::IntoResponse` converts a status or completed response.

The core is independent of the runtime and JSON codec. The
[Rokio transport](transport/lib.rt) borrows the stream for each read and
write. Dropping a worker releases its connection. A canceled write can leave
a partial response.

## Limits and tests

Use trusted loopback input only. The HTTP/1.0 and HTTP/1.1 parser handles
one origin-form request per connection. It permits missing Host for local
fixtures and rejects duplicate Host, duplicate Content-Length, Expect and
transfer codings. Head and body each have a 4,096-byte limit. Responses
fit 2,048 bytes including headers. Keep-alive, streaming bodies, TLS, HTTP/2,
WebSockets, middleware and automatic handler argument extraction remain open.

The integration tests require sibling checkouts named `rokio`, `ravel` and
`ravel-json`. The [router tests](tests/main.rt) cover path precedence,
composition, conflicts and invalid responses. The [HTTP tests](tests/server.py)
check interleaved connections, methods, headers, escaped Unicode, form and
binary bodies, truncated input and ambiguous framing.

## Reproduce the checks

Use Linux, Rustup, Git, Bash, GNU utilities, Python 3 and a C toolchain.
The integration build also needs a sibling [Rokio](https://github.com/KiwiPopLLC/rokio) checkout. On ARM Linux install x86-64 QEMU user mode.
Use paths without whitespace. From this checkout, set up the sibling
Rattle tree once, then run the checks.

```bash
git clone https://github.com/anthropics/rattle.git ../rattle
git -C ../rattle checkout --detach 3237c1496bb7566637d2bacf51c67d8c984d4e56
rustup toolchain install nightly-2026-08-15 --profile minimal
(cd ../rattle/antt && cargo +nightly-2026-08-15 build --locked --release -p antt \
  --config profile.release.lto=false --config profile.release.codegen-units=16)
bash tools/test.sh
```

The tests execute x86-64 Linux programs produced by Rattle Stage 0 with a
minimal bootstrap core. Stage 0 uses `--unproved` and does not verify source
contracts or borrows. Restrict this experiment to trusted local inputs.
