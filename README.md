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
404. Other methods on a matching path return 405 with `Allow: GET`.

## Library boundaries

- [raxum](src/lib.rt) consumes borrowed byte chunks with `Request::push`.
  Call `request.get(b"/hello/")` on a complete request to extract a single
  percent-decoded path segment. Query strings are excluded. A matched
  parameter owns its bytes. `Response::json` frames an already encoded body.
  The core depends on neither a JSON implementation nor a runtime.
- [raxum_rokio](transport/lib.rt) reads and writes through a borrowed Rokio
  stream. The handler owns the request. Dropping the worker releases the
  connection. A canceled write can leave a partial response.
- The example supplies the asynchronous handler and the optional JSON
  dependency. Tracing and error libraries are not required.

Only use trusted loopback input. This is a small HTTP/1.0 and HTTP/1.1
request-line parser, not a general HTTP server. It accepts one request per
connection, ignores headers after detecting the terminator, and does not
process request bodies. There are no TLS, keep-alive or slow-client timeouts.
The request head fits 4,096 bytes and the decoded parameter fits 128 bytes.
The 2,048-byte response limit includes headers.

The integration tests require sibling checkouts named `rokio`, `ravel` and
`ravel-json`. The [router tests](tests/main.rt) exercise fragmented input
and path selection. The [HTTP tests](tests/server.py) start a temporary
server and check concurrency, Unicode, escaped names, bounds and status codes.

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
