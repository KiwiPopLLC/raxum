# Raxum

Raxum is an experimental HTTP router for [Rattle](https://github.com/anthropics/rattle).
The [hello example](examples/hello/main.rt) runs concurrent connections on
[Rokio](https://github.com/KiwiPopLLC/rokio) and uses
[Ravel JSON](https://github.com/KiwiPopLLC/ravel-json) to escape a greeting.

[Axum compatibility and remaining differences](PARITY.md)

```http
GET /hello/Kiwi HTTP/1.1
Host: localhost
```

Returns `{"message":"Hello, Kiwi!"}` with status 200. Unknown paths return
404. A method mismatch returns 405 with an Allow header for the chosen path.

## Routing

```rattle
use raxum::Router;
use raxum::routing::{get, post};

let app = Router::new()
    .route(b"/hello/{name}", get(1))
    .route(b"/hello", get(2).post(3))
    .route(b"/body", post(4));
```

Check `app.validate()` before serving. Use [typed handlers](#typed-handlers)
to extract arguments automatically. For manual dispatch, use
`app.recognize(&request)` and match
the resulting `handler` ID to call an async function. Explicit `u16` IDs let
handlers keep distinct Rattle future types. The [example](examples/hello/main.rt)
shows the dispatch function with optional JSON.

- Combine `get`, `head`, `post`, `put`, `patch`, `delete`, `options`, `trace`
  and `any` on a single path. GET supplies a default HEAD handler.
  Call `response.for_request(&request)` to omit the HEAD body.
- Each segment accepts one nonempty capture, including `/img-{id}.png`.
  Double literal braces as in `/{{id}}`. Static segments win, followed by
  captures with the longest matching literal prefix or suffix, then a
  plain `{name}`. A final `{*tail}` can span slashes, including after a
  literal prefix such as `/log-{*tail}`. The router chooses the path before the method. Retrieve named
  captures with `matched.path(b"name")`. Escaped slashes decode after matching.
- `merge` combines routers. By default `nest` maps the child's `/` to
  the prefix itself. Configure the child with `without_slash_route()`
  (default), `without_root_route()` (slash only),
  `add_slash_handler_to_root_route()` (both), or `route_root(get(id))`
  (a separate handler for the bare prefix). Use `route_root_service(call)`
  for an all-method service on the bare prefix. The child's `/` remains
  the slash route. These builders return a configured Router in place of Axum's separate Nested wrapper.
- A child `fallback` handles unmatched descendants and follows the same
  root policy. Prefix captures remain available, with no matched template.
  A more specific path takes precedence. `method_not_allowed_fallback`
  applies to routes already registered that lack a custom method fallback.
- Duplicate methods, ambiguous captures, invalid patterns and capacity
  errors fail validation. The table holds 16 entries including nested
  fallback prefixes and separate slash routes, 128 bytes and 30 segments per
  pattern. Unmatched paths and methods have separate errors. A failed builder
  retains its first error and refuses dispatch.
- Capture names must be unique within a pattern and use HTTP token bytes
  excluding `*`. Unlike Axum’s matchit router, Raxum allows sibling
  `/{id}` and `/{*rest}` routes. The single segment wins when both match.

### Mounting services

```rattle
use raxum::{Router, Response, Status};
use raxum::routing::MatchedPath;

fn echo(route: &MatchedPath<'_>) -> Response {
    let mut uri = [0u8; 256];
    match route.uri().copy_to(&mut uri) {
        Ok(n) => Response::text(&uri, n),
        Err(e) => Response::error(e),
    }
}

fn routes() -> Router {
    Router::new().route_service(b"/echo", echo)
        .nest_service(b"/files/{tenant}", echo)
        .fallback_service(echo)
}
```

A service owns all methods on its path. `route_service` keeps the path
relative to its enclosing router. `nest_service` strips the matched
prefix, preserving the query and percent escapes. For example,
`/files/a%2Fb/log?x=1` gives the service `/log?x=1`. The bare prefix
and its slash form both give `/`. Use `route.request().original_uri()`
for the original target, `route.path(b"tenant")` for the decoded capture
and `route.nested_path()` for the mount template. The internal wildcard
does not appear in captures or matched templates. Explicit child routes
take precedence over the wildcard. A mount consumes three table slots
and accepts up to 123 prefix bytes and 29 segments. Prefixes cannot
end in a slash or contain a wildcard.

Use `routes().oneshot(request).await` to get the service response.
For HEAD, direct route and mount services keep the body in `oneshot`.
Path fallback services suppress it and retain the representation length.
Use `routes().into_service()` with Rokio's server, which suppresses all
HEAD bodies on the wire.
When mixing services with handler IDs, install the async dispatcher with
`with_state(...).handler(...)`. An ID without a dispatcher returns 500.
Direct services run inside the configured middleware. A path fallback
does not override a method mismatch on another route.

Raxum's `ServiceFn` is a synchronous function pointer borrowing the
matched request. Stateful async work still uses the handler dispatcher.
Tower readiness and arbitrary service futures are unsupported. Manual callers of `recognize` can use `is_service()`
and `call_service()` before inspecting the handler ID. See the
[service cases](integration/services.rt) and [network tests](integration/service.rt).

## Typed handlers

The `handlers!` macro generates an async dispatcher for a group of handler
IDs. Supply the application state type and one label per argument.
The function signature determines each extractor and response type.
Labels are identifiers for readability. The dispatcher accepts zero to
16 arguments per function.

```rattle
use raxum::{Router, extract::State, routing::post};
use raxum_json::{Json, Path, Query};
use ravel::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Drop)]
struct Data { n: u32 }

async fn create(base: State<u32>, id: Path<u32>, q: Query<Data>, data: Json<Data>)
    -> (u16, Json<Data>) {
    (201, Json(Data { n: base.0 + id.0 + q.0.n + data.0.n }))
}

raxum::handlers! {
    dispatch(u32) {
        1 => create(base, id, query, data),
    }
}

async fn serve(listener: &rokio::net::TcpListener) -> Result<(), isize> {
    let service = Router::new().route(b"/items/{id}", post(1))
        .with_state(10u32).handler(dispatch);
    raxum_rokio::serve(listener, service).await
}
```

A POST to `/items/3?n=2` with JSON body `{"n":5}` returns 201 and
`{"n":20}`. The dispatcher reads arguments from left to right, stops at
the first rejection and converts the handler result through
`IntoResponse`. Only the final argument can use `FromRequest` to read
the body. Earlier slots accept `FromRequestParts`, `State` and typed
`Path`. Borrowed views such as `OriginalUri<'_>` and `Raw<'_>` remain
valid across an await in the handler.

Use `State<S>` for a copy of the application state. Implement
`extract::FromRef<S>` for a smaller type to request just that projection.
Use `core::Option<Json<T>>` to accept a missing JSON content type or
`Result<Json<T>, JsonRejection>` to handle a rejection yourself.
`Result<T, T::Rejection>` works with both request extraction traits.
Direct `Query` and `Form` arguments return detailed rejection responses.
Capturing their extraction result uses their original `Status` rejection.

Use function identifiers in the table and import functions from other
modules before referencing them. An unmapped ID returns 500. See the
[handler tests](integration/handlers.rt) for nested routes, middleware,
cancellation, custom gates and body limits.

## Serving requests

```rattle
use raxum::{Router, Request, Response, Status};
use raxum::routing::get;
use rokio::net::TcpListener;

async fn respond(app: Router, request: Request, version: u32) -> Response {
    match app.recognize(&request) {
        Ok(route) => {
            if route.handler == 1 && version == 2 { return Response::text(b"v2", 2); }
            Response::error(Status::Internal)
        }
        Err(status) => Response::error(status),
    }
}

async fn run(listener: &TcpListener) -> Result<(), isize> {
    let service = Router::new().route(b"/version", get(1))
        .with_state(2u32).handler(respond);
    raxum_rokio::serve(listener, service).await
}
```

The handler takes an owned router, request and copy of the application
state. It returns a future that produces a response. State must implement
`Copy` and `Drop`. Each connection gets its own copy of the route table.
Handler futures and state must be `'static` when using the Rokio adapter.
The core service can also be called directly with `service.call(request).await`.

Add up to eight synchronous middleware layers with `.layer(...)`.
`middleware::from_fn` accepts a request guard returning `Result<(), Response>`.
An error supplies the response and skips the handler and inner layers.
`middleware::map_response` transforms responses on the way out. The last
layer added is the outermost. The service suppresses HEAD bodies after
applying response maps. Validation returns `-28` for too many layers and
`-22` for invalid routes.

`raxum_rokio::serve` spawns up to twelve connections in a Rokio
`JoinSet`. When all slots are busy, the accept loop waits for a completion.
HTTP/1.1 connections serve up to 100 requests in order. The adapter retains
pipelined bytes across requests, including bytes after a chunked body.
A successful upgrade transfers the stream to the callback. A rejected
WebSocket upgrade can reuse the connection. Connection close, CONNECT, HTTP/1.0,
a framing error or a timeout ends reuse. Idle waits between requests
last at most ten seconds. The receive, handler and write phases each
have a separate ten-second timeout.
Dropping the server requests cancellation of outstanding jobs. For a
graceful stop, await `raxum_rokio::serve_with_graceful_shutdown(listener,
service, signal)`. A signal future returning `()` stops accepts and waits
for accepted requests to finish. Idle keep-alive connections wake on
shutdown. Queued requests after the active request are discarded. The caller retains the listener. The
shutdown future shares the 16-descriptor wait limit with the accept loop. The [service test](integration/service.rt) exercises the shutdown
sequence, guard rejection, response mapping and typed state.

Build [crates-shutdown](crates-shutdown) like the hello example. The
[server](examples/shutdown/main.rt) prints its loopback port. Request
`GET /slow`, then send SIGTERM or Ctrl+C after it prints `started`.
The server prints `stopping` and finishes the response with `finished`.
`GET /health` responds immediately with `ok`.

## Requests and responses

`Request::push` consumes borrowed chunks until a complete head and framed
body arrive. For pipelining, use `push_from(&bytes, start, end)`. Its
return value is the absolute offset of the first unread byte. Pass the
remaining bytes to a new request once `is_complete()` returns true.
`keep_alive()` reports whether the request permits connection reuse.
The request exposes `method()`, case-insensitive `header`, `query`,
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
write. Its standalone `receive` helper handles one request and discards
read-ahead. Use `serve` for persistent connections. The builder still
emits Connection: close by default. The server removes it only after
checking framing and deciding to reuse the socket. Dropping a worker releases its connection. A canceled write can leave
a partial response.

## Typed JSON

The optional [raxum_json](json/lib.rt) crate depends on Ravel and Ravel JSON.
Its [test manifest](crates-json) needs no transport. The example accepts
`POST /json` and echoes an object with a numeric `id` and a boolean `active`.

```rattle
use raxum::{Request, Response};
use raxum::response::IntoResponse;
use raxum_json::Json;
use ravel::{Serialize, Deserialize};

#[derive(Serialize, Deserialize, Drop)]
struct Item { id: u32, active: bool }

fn echo(request: &Request) -> Response {
    match Json::<Item>::from_request(request) {
        Ok(item) => item.into_response(),
        Err(e) => e.into_response(),
    }
}
```

`Json::from_request` accepts `application/json` and structured JSON subtypes
such as `application/problem+json`. It checks the subtype and last suffix
and validates MIME parameters even when the decoder ignores their values.
Use `application/json; charset=utf-8`. A space before the semicolon or
an unterminated quoted parameter yields 415. Framing rejects duplicate
Content-Type headers.

Missing or unsupported types yield 415, syntax errors 400 and incompatible
data 422. `JsonRejection::into_response()` sends a UTF-8 plain-text body.
`body_text()` returns the same message as an owned, serializable
`raxum_json::RejectionText` of at most 128 bytes. Read `len()` bytes of
`as_bytes()`. Build a custom JSON response with the original status.

```rattle
use ravel::Serialize;
use raxum::response::IntoResponse;

#[derive(Serialize, Drop)]
struct Problem { message: raxum_json::RejectionText }

fn problem(e: raxum_json::JsonRejection) -> raxum::Response {
    (e.status().as_u16(), raxum_json::Json(Problem { message: e.body_text() })).into_response()
}
```

The rejection retains the original codec error for inspection.
Syntax responses include the parser message, line and byte column.
The original zero-based byte offset is still available on the codec error.
Schema responses report the category, line and column. Short paths
such as `rows[1].id` precede the reason. They can include map keys.
The HTTP response omits paths over 18 bytes or containing characters
outside ASCII letters, digits, underscores, hyphens, dots and brackets.
The codec error retains the longer diagnostic up to 128 bytes. Use
the companion Ravel and Ravel JSON branches for path support.

Extraction uses 256 document entries and 4,096 bytes of string storage.
Exhausting the parser document yields 413. Use `Json::from_bytes` with
your own document to set those limits when decoding an already framed body.
Encoding or response overflow yields 500.
The [JSON tests](tests/json.rt) use Ravel's `rename_all_fields` for nested
tagged commands. A missing required `userId` or an integer outside the
declared range returns 422. A missing optional `isAdmin` encodes as null.
With Ravel's enum overrides the same tests accept legacy actions `set`
and `update`, emit `edit`, and preserve the spelling of `user-id` and
`active`. The undeclared name `edit_user` returns 422.

## Limits and tests

Use trusted loopback input only. The HTTP/1.0 and HTTP/1.1 parser handles
origin-form requests. It permits missing Host for local
fixtures and rejects duplicate Host and duplicate Content-Length.
The Rokio server uses HTTP/1.0 status lines for complete HTTP/1.0 requests.
For HTTP/1.1 with `Expect: 100-continue` and a nonzero Content-Length or
chunked transfer coding it sends one interim reply per validated head,
including when the body arrives in the same read. Unknown expectations
are ignored. The buffered adapter reads the entire body before routing, so it
may send an interim reply even when a handler will ignore the body.
Standalone parsers can call `Request::take_continue()` after each successful
push to consume the signal.
HTTP/1.1 accepts a single chunked transfer coding without Content-Length.
Chunks may span reads. Only decoded body bytes are stored. Size lines
accept 1 to 16 hexadecimal digits. Extensions after a semicolon are
ignored with a cumulative 4,096-byte limit. Bare LF and control bytes
other than tabs are rejected in extensions. After completion, use
`Request::trailer(b"X-Check")` to read a trailer separately from the
initial headers. Trailer names are case insensitive. Content-Length,
Transfer-Encoding, Host, Connection and Trailer are rejected as trailers.
Additional transfer codings are unsupported. The head, decoded body
and trailer lines each have a 4,096-byte limit and share 8,192 bytes
of storage. Responses
fit 2,048 bytes including headers. The optional [HTTP/2 adapter](http2/README.md) serves
multiplexed requests through the same router. It requires libnghttp2.
Automatic TLS negotiation and streaming router handlers remain open.

The integration tests require sibling checkouts named `rokio`, `ravel` and
`ravel-json`. The [router tests](tests/main.rt) cover path precedence,
composition, conflicts and invalid responses. The [HTTP checks](integration/main.rt)
exercise methods, headers, percent decoding, forms, binary bodies,
truncated input and ambiguous framing.

Use `routing::on(MethodFilter::GET.or(MethodFilter::QUERY), id)` to
share a handler. Combine disjoint handlers with `MethodRouter::merge`.
A method-level `fallback(id)` handles unmatched verbs on that route.
CONNECT and QUERY use the existing path-based request parser. CONNECT
tunneling and authority-form request targets are unsupported.

## Build and test

The core tests use the bootstrap core from a sibling `rokio` checkout.
The hello example also needs sibling `ravel` and `ravel-json` checkouts.

Use the [self-hosted Rattle compiler at 3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle#building-from-source)
on x86-64 Linux. Put its `rattle/build` directory on `PATH` and run these
commands in Bash from the repository root.

```bash
manifest=crates
mapfile -t inputs < <(sed 's/ /=/; s/ /,/g' "$manifest")
rattle build --unproved --crate-name app --output ./test-app \
    --library-crates core,os "${inputs[@]}" && ./test-app
```

A successful test exits with zero. This build skips proofs. Use trusted
local fixtures only.

Use [crates-json](crates-json) for [typed JSON tests](tests/json.rt).
Use [crates-handlers](crates-handlers) for the typed dispatcher with
Rokio, Ravel and Ravel JSON.
Use [crates-http](crates-http) for the HTTP loopback tests and
[crates-service](crates-service) for the concurrent shutdown test.
Both need a sibling Rokio checkout with `task::JoinSet`. The service test
uses IPv4 and IPv6 loopback with Rokio IPv6 support. It skips the second
run if Linux reports that the family or loopback address is unavailable.
Use [crates-hello](crates-hello) as the manifest for the network example.
The executable prints its chosen loopback port and serves until stopped.

`response::IntoResponse` accepts `()`, byte arrays, borrowed byte arrays, `Html { body }` and `Result<T, E>` where both variants convert to responses. Arrays use `application/octet-stream`. HTML uses UTF-8. The 2048-byte limit includes headers.

`Request::original_uri`, `raw_query` and `raw_form` borrow undecoded request bytes. `raw_query` distinguishes absence from a trailing `?`. Forms read the query for GET and HEAD, following [Axum b04b298](https://github.com/tokio-rs/axum/blob/b04b298/axum/src/extract/raw_form.rs). Published Axum 0.8.9 applies this rule only to GET. Other methods require a URL-encoded form body.

`routing::MatchedPath::as_str` returns the matched template as a bounded
`Param`, including capture names. A fallback without a template returns
`Status::NotFound`.

### Route metadata on requests

After `Router::recognize_mut`, `Service::call` or `Router::oneshot`
selects an endpoint, its request supports these `extract_parts` values.
For a route `/users/{id}` nested at `/org/{tenant}`, the request
`/org/a%2Fb/users/3?q=x` produces the following values.

| Extractor | Access | Value |
| --- | --- | --- |
| `extract::OriginalUri` | `.0` | `/org/a%2Fb/users/3?q=x` |
| `http::Uri` | `.0` | `/users/3?q=x` |
| `extract::MatchedPath` | `.as_str()` | `/org/{tenant}/users/{id}` |
| `extract::NestedPath` | `.as_str()` | `/org/{tenant}` |

`Request::uri()` also returns the current URI. Both URI views borrow
the request. The template extractors own their 128-byte values. A missing
required template rejects with `Status::Internal`. Path fallbacks lack a
matched template, and only nested endpoints have a mount template.
Outer middleware sees the original URI and the matched path before mount
stripping. Read-only `recognize` leaves the request unchanged. Use the
returned `routing::MatchedPath` directly in that case. See the
[metadata tests](tests/metadata.rt) and [service checks](integration/services.rt).

### Request extractors

`Request::extract_parts` accepts implementations of `extract::FromRequestParts`,
including `RawQuery<'_>` and `OriginalUri<'_>`. Use `Request::extract` with
`extract::FromRequest` for `RawForm<'_>` or the optional JSON adapter.
Raw values borrow the buffered request. Extraction runs synchronously,
can be repeated, and has no application state argument.

`request.extract::<core::Option<Json<Input>>>()` uses
`OptionalFromRequest`. A complete request without a Content-Type header
returns `Ok(None)` even with a body. A present, non-JSON media type
returns 415. JSON syntax errors return 400 and schema errors return 422.
`Json<T>` supports immutable and mutable dereferencing. See the
[JSON fixtures](tests/json.rt) and [raw extractors](tests/main.rt).

### Middleware on matched paths

Apply `service.route_layer(middleware::from_fn(gate))` after building
the service. This scopes the guard to matched paths, including method
mismatches and explicit fallbacks. A default 404 bypasses both guards
and response maps added with `route_layer`. Ordinary `layer` still runs
on all requests. Scoped and ordinary layers share the eight-layer limit
and run in the same order. A scoped layer on a service without routes
or an explicit fallback fails validation with -22. See the
[service tests](integration/service.rt).

The [JSON integration tests](tests/json.rt) include nested flattened
Ravel records and a typed map for extra fields. They require matching
Ravel and Ravel JSON checkouts with flatten support. Exceeding the
destination map's entry limit returns 422, just like an incompatible
field value. Exceeding the parser document capacity returns 413.

### Response tuples

With `raxum::response::IntoResponse` in scope, use
`(201u16, [(b"X-Mode", b"echo")], body).into_response()` to set a
status and headers. The body may itself be a response, a typed JSON
wrapper or another convertible value. The [hello example](examples/hello/main.rt)
uses this form for POST requests. A bare status code creates an empty body.

`IntoResponseParts` accepts a status, an array of borrowed header pairs,
an optional part, unit or `AppendHeaders`. A tuple accepts up to eight
parts before its body. They apply from left to right. Pairs in one array
must have matching byte-array lengths. Header names replace previous
values case-insensitively. Use
`AppendHeaders([(b"Set-Cookie", b"a=1"), (b"Set-Cookie", b"b=2")])`
to preserve both values. Header arrays and `AppendHeaders` can also be
standalone responses with an empty body. The framing headers
Content-Length, Transfer-Encoding and Connection stay under builder control.

To keep conversion failures visible, an ordinary status tuple preserves all 500 responses,
including deliberate ones. Use `(ForceStatusCode(202), body)` to override
that behavior. Selecting 204 or 304 suppresses the body and Content-Length.
Invalid headers and capacity failures produce a bounded 500 response.

### Typed queries and forms

The optional `raxum_json` adapter provides Ravel-backed Query and Form
alongside Json. See [the extractor tests](tests/json.rt).

```rust
let page: Result<Query<Page>, Status> = req.extract_parts();
let submission: Result<Form<Page>, Status> = req.extract();
```

Query reads the query string. Its `try_from_uri` takes the parsed request.
Form uses the query for GET and HEAD. Other methods require
`application/x-www-form-urlencoded`. Invalid records return 400 for the
query, 422 for a form body and 415 for unsupported media. Form responses
encode spaces as plus, percent-escape other reserved bytes, omit null
values and return 500 on encoding failure.

Use flat records with text, `char`, bool, numeric, optional and
`ravel::Sequence` fields. Repeated keys require a sequence. For example,
`?tag=rust&page=2&tag=rattle` produces two tags in arrival order.

```rattle
#[derive(Serialize, Deserialize, Drop)]
struct Search {
    tag: ravel::Sequence<ravel::Text, 8>,
    page: core::Option<u8>,
}
```

A single tag produces a one-element sequence. Wrap it in
`core::Option` to accept an absent tag. For `?tag=&page=`, the tag is an
empty string and page is absent. Empty optional numbers and booleans
decode as `None`. Empty optional strings are present. An invalid value
or a list exceeding its declared capacity rejects the request.

Use `ravel::Map<ravel::Sequence<u8, 4>, 8>` for dynamic keys, or
`ravel::Sequence<(ravel::Text, ravel::Text), 32>` for ordered pairs.
Encoding a map groups values by key. Encoding ordered pairs preserves
interleaved keys. Each non-null list element generates one pair.

Both keys and values use percent decoding and UTF-8 replacement.
Malformed percent escapes stay literal. A character field accepts one
Unicode scalar after decoding. For example, `?c=%F0%9F%98%80` produces
one emoji and `?c=ab` fails with 400.

Decoding accepts up to 32 pairs and 4096 raw bytes. Each decoded
component fits 128 bytes after replacement, with 4096 bytes of shared
text storage. Form responses have 130 document nodes, 4096 bytes of
text storage and a 1792-byte encoded body limit. Numeric input uses
Ravel decimal syntax after normalizing a leading plus and leading
zeros. Integer fields reject decimals, exponents and negative unsigned
input, including `-0`. Nested objects and nested lists remain unsupported.

### Query and form rejections

Use `Query::<T>::try_from_uri_detailed(&req)` or
`Form::<T>::from_request_detailed(&req)` for structured errors.
`QueryRejection` and `FormRejection` expose `status()`, `body_text()`
and `IntoResponse`. The original `extract_parts()`, `extract()` and
`try_from_uri()` methods still return `Status` on failure.

```rattle
use raxum::response::IntoResponse;
use raxum_json::{Form, Query};

fn search(req: &raxum::Request) -> raxum::Response {
    match Query::<Search>::try_from_uri_detailed(req) {
        Ok(Query(filters)) => Form(filters).into_response(),
        Err(rejection) => rejection.into_response(),
    }
}
```

A decode rejection carries a `FormError` with the Ravel error in
`source`, optional decoded field name and zero-based index, and a
`FormReason` for primitive conversions. For example, a bad second
integer in a repeated `id` field produces a path of `id[1]`.
Ordinary ASCII field names up to 36 bytes appear in the 128-byte
message. Longer names and names with unusual punctuation are omitted
from the response. Invalid booleans and characters report the expected
type without echoing the submitted value.

The decoder tracks the last field lookup and item visited. Custom
decoders and aliases can report the last key probed for a missing
field. With multiple invalid fields, Ravel can report a different
first error because it visits fields in declaration order. See the
[rejection tests](tests/json.rt) for limits, media types and examples.

### Listeners and connection limits

The Rokio adapter accepts TCP and Unix listeners. Import
`raxum_rokio::{Listener, ListenerExt}` to use `local_addr`, `tap_io`
and `limit_connections`. The tap takes a function pointer and runs once
per accepted stream. For example, set TCP_NODELAY there. The
[service tests](integration/service.rt) cover cancellation, connection
limits, Unix HTTP pipelining and graceful shutdown.

`listener.limit_connections(4)` returns a Result because allocating
the Rokio semaphore can fail. It waits for a permit before accepting.
The returned stream holds that permit through idle periods and releases
it on drop. Canceling an accept returns any reserved slot. A zero limit
keeps accepts pending. The server's twelve-connection ceiling still
applies. Listener errors propagate as signed OS errors. The caller
retains the listener and owns cleanup for filesystem socket paths.

For closed request schemas, place `#[ravel(deny_unknown_fields)]` above
the struct inside `ravel::record!`. Unknown keys yield 400 for Query
and 422 for JSON and POST Form. [Extractor tests](tests/json.rt) also
show how a transparent ID wrapper accepts a scalar and how an alias
is normalized to the canonical field name in a form response.

### Typed path captures

After `router.recognize(&request)`, use the optional adapter to
deserialize named records, ordered tuples or one scalar. A single
`Path<char>` capture accepts `%E2%82%AC` (the euro sign) and rejects
`e%CC%81` (two scalars) with 400.

```rust
let Path((page, name)) = match Path::<(u8, ravel::Text)>::from_matched(&matched) {
    Ok(v) => v, Err(status) => return Response::error(status),
};
```

Import `raxum_json::Path`. This accepts the matched route explicitly
because the request does not store router state. The core iterator
`matched.path_params().next()` returns decoded name/value pairs without
Ravel. Captures are split before percent decoding. A literal plus stays
a plus and invalid percent escapes stay literal. The older single-name
`matched.path` helper retains its strict percent checks.

Use `Path::<T>::from_matched_detailed` to keep the `PathRejection`.
For a `FailedToDeserializePathParams` rejection, call `kind()` to
borrow the `PathErrorKind` or `into_kind()` to take it. The `source`
field retains the underlying Ravel error. Both the inner error and the
rejection expose `status()` and `body_text()`. The text fits 384 bytes.
The ordinary handler rejection includes decoded values in plain text.
For paths with sensitive values, accept the result in your handler
and return a generic response.

```rattle
async fn check_id(input: Result<Path<u8>, raxum_json::PathRejection>) -> u16 {
    match input { Ok(_) => 200, Err(e) => e.status().as_u16() }
}
```

A handler taking `core::Option<Path<u8>>` can serve both `/items` and
`/items/{id}`. Use `Path::<u8>::optional_from_matched` for the same
behavior outside a handler. Only a count mismatch with zero captures
produces `None`. Malformed input still fails. A target that accepts zero
captures, such as `()`, can succeed with `Some`. To read ordered names
and values together use `Path<ravel::Sequence<(ravel::Text, u8), 8>>`
with a suitable element type and capacity.

Typed extraction rejects invalid UTF-8 and invalid values with 400.
A scalar, tuple or tuple struct with the wrong capture count yields 500.
Tuple structs count fields read from the path before decoding values.
A skipped field consumes no capture. A defaulted field still requires
one capture, as in Axum. This uses Ravel’s `check_tuple_struct_len` hook.
The adapter
uses up to 128 decoded bytes per capture and a 4096-byte document.
See [path tests](tests/json.rt).

The [nested JSON command tests](tests/json.rt) exercise two internal
tags in one object. Syntax errors return 400, an unexpected field in a
strict payload returns 422 and an unsupported scalar payload during
response serialization returns 500.

### WebSockets

Build [the routed example](examples/ws-router/main.rt) with
`manifest=crates-ws-router`. On the same listener, GET `/health` returns
`ok`, `/` upgrades to an echo socket and `/rooms/{name}` requires the
example header `x-pass` and greets the peer with the decoded name.
The header check only demonstrates extractor rejection.

Import `raxum_rokio::ws::UpgradeExt` and take `extract::WebSocketUpgrade`
in a handler. Return `ws.on_upgrade(echo)` for an async function taking
`WebSocket<TcpStream>`, or `ws.on_upgrade_with(context, greet)` to pass
owned state as a second argument. Use the listener's exact `Io` type,
including wrappers. Custom listener streams must implement `core::any::Any`.

The pending callback occupies one response extension slot. The server
checks the original offer and final handshake, flushes the 101 response,
then passes the socket and any buffered frame bytes to the callback.
Replacing the response or failing the flush cancels the handoff. A bare
101 or a mismatched stream type yields 500. The detached callback frees
the HTTP job slot but retains any connection permit. Graceful shutdown
does not wait for detached callbacks. Apply session timeouts in user code.

#### Direct upgrade

Build [the loopback echo server](examples/ws/main.rt) with
`manifest=crates-ws`. Connect to the printed port with a WebSocket client.
It accepts one connection at a time with a ten-second session timeout.

* Pass an owned Rokio stream directly to `raxum_rokio::ws::receive`.
  This preserves frames read with the HTTP headers. Check `request()` for
  the correct path, origin and application credentials before upgrading.
  Use `reject(&response).await` to refuse a session.
* Call `protocol(b"chat").protocol(b"other")` in server preference order
  or use `protocols` for an array of equal-length names. Each call to
  `protocols` replaces the previous selection and clears it on a miss.
  The singular `protocol` helper keeps the first match.
* For custom negotiation, iterate `requested_protocols().next()` using
  one saved iterator. It yields owned `Param` values in byte order with
  duplicates removed. It borrows the upgrade while scanning the bounded
  header. Finish iterating before calling `set_selected_protocol(param)`.
  Choose a name offered by the client. The setter checks for a single
  nonempty HTTP token and preserves the previous choice on error.
  Inspect `selected_protocol()` before calling `on_upgrade().await`.
  See the [negotiation tests](tests/ws.rt).
* `recv().await` yields optional results. It joins fragments, validates text,
  replies to ping and echoes a peer close before yielding those messages.
  Close payloads include the two-byte network-order status if present.
  After sending a close, keep receiving until the peer closes.
* `send(message).await` validates the payload and flushes one frame.
  Canceling a pending read preserves the decoder. Canceling a write,
  including an automatic reply, makes the socket terminal. Drop it to
  release the transport. Dropping a pending upgrade closes its stream.
* Both inbound limits default to 4096 bytes. `max_frame_size` and
  `max_message_size` can lower them. Control frames hold up to 125 bytes.
  Client masking is required unless `accept_unmasked_frames(true)` is set.
  Keep the default for RFC 6455 clients.

The independent `extract::ws` module exposes `WebSocketUpgrade` through
`FromRequestParts`, its handshake `response()`, the bytewise `Decoder`
and `Message::encode`. The RFC challenge response authenticates neither
the client nor the server.

### Server-sent events

Use `response::sse::Event::default().id("1").event("tick").data("ok")`.
`retry` takes milliseconds. `into_data_writer` preserves CR, LF and CRLF
across writes. Byte writes expect UTF-8 from the caller. Import
`raxum_json::JsonData` for compact JSON through `json_data`.
`Event::raw` copies complete frames verbatim, including any terminator.
`finalize()` returns bytes and length or an error for duplicate fields,
invalid field separators, NUL in an ID or more than 1024 framed bytes.

`response::Sse::new([event, ...]).into_response()` sends a finite batch
with the event-stream content type and no-cache header. The entire HTTP
response must fit 2048 bytes. Invalid frames or overflow produce HTTP 500.
Each event occupies a fixed buffer, so keep arrays small.

For open-ended responses use `raxum_rokio::sse::Sse::new(receiver)` with a
bounded Rokio mpsc channel of events. Call `reply(socket, &request).await`
after `receive`. This transport helper owns one connection independently
of the buffered router. It flushes each event, uses HTTP/1.1 chunked
framing or HTTP/1.0 EOF framing, and closes after draining the channel.
HEAD sends headers only. Other methods besides GET and HEAD receive 405.
Each event still has a 1024-byte limit. Total stream length is unbounded.

Enable heartbeats with `keep_alive(KeepAlive::new())`. The default comment
is sent after 15 seconds of inactivity. Set `interval` with a Rokio duration
or milliseconds and customize `text` or `event`. A zero interval is invalid.
A disconnected peer is detected on a write. Without a heartbeat an idle
producer needs cancellation or a deadline. Dropping the reply future closes
the receiver and socket, including during a partial chunk. After headers
are sent a bad event ends the connection without a final chunk.

Build [the loopback example](examples/events/main.rt) with
[crates-events](crates-events). It prints the port and streams 300 JSON
events per GET, pausing after three to demonstrate keep-alive comments.
The example handles one connection at a time with a ten-second deadline.

The optional [notification test](integration/notifications.rt) also
needs a sibling `rokio-postgres` checkout. The manifest gives that crate
direct access to Rokio’s bootstrap `os` bindings for host selection. Build with
[crates-notifications](crates-notifications) and pass the port of a
disposable trusted loopback cluster on stdin. Empty input skips live
I/O. Two clients exchange three notifications. The listener borrows a
PostgreSQL connection and awaits its message poller for each change.
The test checks typed
JSON decoding, rejection of malformed payloads, subsequent recovery,
one-slot channel backpressure, the HTTP body and database reuse.

### Multipart uploads

Use `req.extract::<raxum::extract::Multipart<'_>>()` on a complete request.
The optional extractor returns `None` for absent or non-multipart content
types. A missing form-data boundary rejects with 400. Call `next_field()`
until it returns `Ok(None)`. Field names, file names, content types,
`headers().get(b"X-Test")` and `bytes()` borrow the request. Treat filenames
as untrusted metadata. Repeated names stay in wire order.

[Upload tests](tests/multipart.rt) cover the same cases exercised against
[Axum Multipart](https://github.com/tokio-rs/axum/blob/b04b298/axum/src/extract/multipart.rs)
including a truncated final field that fails on read. Both fixed-length and
chunked input use the existing 4096-byte decoded body limit. The synchronous
parser accepts boundaries of 1–70 bytes and CRLF framing. It returns at most
one nonempty chunk per field. Network streaming, charset conversion,
escaped quotes in disposition parameters and Axum's detailed rejection
bodies are outside this implementation.

### Streaming request bodies

For uploads larger than the buffered router's 4,096-byte limit, use
[the Rokio body adapter](transport/body.rt). Build the
[upload example](examples/upload/main.rt) with `manifest=crates-upload`.
It prints a loopback port and accepts one request per connection.
Run `curl --data-binary abc http://127.0.0.1:$port/body` with that port
to get `3 294` (byte count and sum). Uploads over 2 MiB return 413.

* Wrap an async byte stream in `body::Connection::new(io)`.
  `receive(limit).await` checks the head, handles 100 Continue and returns
  a bodyless request for routing and a live body borrowing the connection.
  The limit counts decoded bytes. The head, trailer and extension limits
  above still apply.
* As in [Axum](https://github.com/tokio-rs/axum/blob/b04b298/axum/src/body/mod.rs),
  call `body.into_data_stream()` and await `next()` until `Ok(None)`.
  Use the first `len` bytes of each window of up to 1,024 bytes. Window
  boundaries can differ from HTTP chunk boundaries. Read trailers with
  `stream.trailer(b"X-Check")` after completion. To collect instead, call
  `body::to_bytes(body, limit, &mut out).await`. Both the additional limit
  and output capacity must accommodate the payload. Ignore output on error.
* Canceling a pending `next()` preserves framing for a retry. Canceling
  `receive`, abandoning an unfinished body or a framing failure prevents
  reuse. Errors distinguish HTTP statuses, signed I/O errors, premature
  EOF and a closed connection. Write replies via `get_mut()` after releasing
  the body. Keep reads inside the adapter so pipelined bytes are retained.

The standalone [BodyDecoder](src/http/stream.rt) exposes the same framing
without I/O. Drain `data()` before resuming `push_from` at its returned
offset. [Split-input tests](tests/stream.rt) cover fixed and chunked data.
[Transport checks](integration/body.rt) exercise cancellation, pipelining
and limits. Router handlers, JSON and multipart extraction still buffer input.

## Streaming responses

The [download example](examples/download/main.rt) uses
`manifest=crates-download`. It prints a loopback port. Run
`curl -sS http://127.0.0.1:$port/ | wc -c` to receive 2,097,171 binary
bytes. Use `/empty` for an empty response or `/fail` to interrupt the
transfer after 1,024 bytes.

`raxum_rokio::body::Body::from_stream(source)` accepts a Rokio
`mpsc::Receiver<Bytes, N>`, `mpsc::UnboundedReceiver<Bytes>`, a request
data stream, or a custom `body::TryStream`. Use a bounded channel to
apply backpressure to a producer. An unbounded producer can queue frames
until memory runs out. Dropping either body closes its receiver and
rejects subsequent sends.

The async `TryStream::try_next` returns `Result<Option<Bytes>, Error>`.
Each frame has a 1,024-byte buffer and a valid prefix length. A larger
length fails with `Error::Io(-22)`. There is no total response limit.
Use `into_data_stream().next().await` to pull individual frames or
`body::to_bytes(body, limit, &mut out).await` for bounded collection.

Call `body.reply(socket, &request).await` to send a standalone HTTP 200
response. It owns the connection and closes it after one response. It
sets no media type. HEAD skips the source entirely. Empty frames produce
no wire data. Each nonempty write finishes before the next pull. A source
error interrupts HTTP/1.1 chunking without a terminator. HTTP/1.0 uses
EOF, so the client cannot distinguish a truncated body from success.
Canceling the reply drops its source and socket. An idle source may not
detect a disconnected client until the next write. Use an outer timeout
to bound the wait. Streaming responses currently bypass buffered router
handlers and their middleware.

### Response extensions

Return `(Extension(value), body)` to pass typed metadata to response
middleware. Read it with `response.extensions().get::<T>()` or remove it
with `response.extensions_mut().remove::<T>()`. The same limits apply as
for request extensions. Later tuple entries replace earlier entries of
the same type. Metadata stays local and never becomes a header on its own.
Use response builders or `IntoResponse` in place of struct literals now
that `Response` owns a private extension map.

### Request extensions and peer addresses

Use the matching Rokio bootstrap core with `core::any::TypeId`.
`request.extensions_mut().insert(value)` returns the previous value
of the same type, if any. Access entries with `get::<T>()`,
`get_mut::<T>()`, `remove::<T>()` or `clear()`. Keys include generic
arguments. A request owns up to eight static values, each in its own
4096-byte page. Insertion returns -28 for a ninth type, -75 for a
value too large or over-aligned, and -12 for allocation failure.
Replacing an existing type works at capacity. Dropping the request
also drops any values still in the map.

`request.extract_parts::<Extension<T>>()` copies a value out or
rejects the request with status 500. Use `Option<Extension<T>>` to
allow a missing entry. Borrow non-copy values directly from the map.

For TCP, pass `app.into_make_service_with_connect_info::<SocketAddr>()`
to `raxum_rokio::serve` or `serve_with_graceful_shutdown`. A router
of mounted services and a configured async service both support this
method. Read the address with
`request.extract_parts::<raxum::extract::ConnectInfo<SocketAddr>>()`.
The listener supplies the address, independent of forwarding headers.
Plain services and `into_make_service()` omit this entry.

A custom `extract::connect_info::Connected<A>` implementation takes the
owned listener address once per connection. Its copyable result is
inserted before guards on every request, including keep-alive requests.
Tests can insert `MockConnectInfo<T>` as a fallback. An actual
`ConnectInfo<T>` takes precedence. The adapter supplies the address
only, without access to the live stream. See the
[ownership tests](integration/extensions.rt) and
[TCP and Unix examples](integration/service.rt).

### Async middleware and header edits

Use the `raxum::from_fn!` macro with an async function. The existing
`middleware::from_fn` function still accepts synchronous guards.

```rust
use raxum::{Request, Response};
use raxum::middleware::Next;

async fn audit(mut req: Request, next: Next) -> Response {
    if let Err(e) = req.headers_mut().insert(b"x-checked", b"yes") {
        return Response::error(e);
    }
    let mut response = next.run(req).await;
    if let Err(e) = response.headers_mut().insert(b"x-audited", b"yes") {
        return Response::error(e);
    }
    response
}

// Attach with service.layer(raxum::from_fn!(audit)).
```

The last layer added runs first. Return early to bypass the remaining
layers or consume `Next` once to continue. Middleware can return any
`IntoResponse` value. Outer maps see rejected responses. The service
strips HEAD bodies after the outermost layer returns. Use `route_layer`
to skip the default 404. Layer scope uses the original path.

Read application state with `next.state::<T>()`. For independent state,
use `raxum::from_fn_with_state!(&CONFIG, audit)` with a static value.
Only that layer sees the override. A mismatched type returns
`Status::Internal`. Service calls require static, copyable application
state with compiler type identity, and static handler futures. The
macros adapt named functions. They do not capture local variables.

`headers_mut().insert` replaces all occurrences regardless of name case.
`append` retains prior values and `remove` deletes all occurrences.
Each returns whether the name was already present. `header` reads the
first value on either message. Completed requests retain their 4096-byte
head and 8192-byte total limits. Responses retain their 2048-byte limit.
Invalid names, line breaks, framing edits and overflows leave the message
untouched. Content-Length, Transfer-Encoding, Connection, Expect, Upgrade
and Trailer are reserved. See [middleware tests](integration/around.rt).

Only the async middleware path allocates a continuation. The target
and each live async frame own page-rounded mappings, released on
completion or cancellation. Allocation failure yields a 500 response.
`Next::run` returns a small owning future. The eight-layer limit includes
synchronous guards and response maps. This API operates on buffered
requests and responses. Streaming connections use the transport API.

### Per-route limits for buffered extractors

Set a limit on the method, on existing routes with `Router::route_layer`,
or on existing routes and the custom fallback with `Router::layer`.

```rust
use raxum::{Router, extract::DefaultBodyLimit, routing::{post, put}};

fn routes() -> Router {
    Router::new()
        .route(b"/item", post(1).layer(DefaultBodyLimit::max(128)))
        .route(b"/item", put(2))
        .route(b"/bulk", post(3).layer(DefaultBodyLimit::disable()))
        .layer(DefaultBodyLimit::max(512))
}
```

POST to `/item` permits 128 decoded bytes, PUT permits 512 and
`/bulk` retains the 4096-byte framing cap. The innermost limit wins.
Methods and routes added after the layer are unaffected. A zero limit
allows an empty body. A larger limit or `disable()` cannot grow the
buffer. Axum's default buffered extractor limit is 2 MiB.

`Service::call` and `Router::oneshot` install the policy before calling
the selected handler or direct service. For manual dispatch, call
`router.recognize_mut(&mut request)` and extract from the returned
`MatchedPath::request()`. Read-only `recognize(&request)` only looks up
the route and does not install layers.

`request.extract::<raxum::extract::Bytes<'_>>()` borrows the decoded
body. This extractor, `Request::body`, JSON and body-based forms return
HTTP 413 on excess input. Multipart checks on the first `next_field()`.
JSON and form media-type checks run before body extraction. GET and
HEAD form queries and handlers that ignore the body do not consume
this limit. The separate streaming API still takes its own limit in
`Connection::receive(limit)`. See the [service tests](integration/limits.rt)
and [extractor tests](tests/multipart.rt).
