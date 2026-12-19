# HTTP/2 over Rokio

Use `raxum_h2::serve_connection(&mut io, &service).await` after choosing
HTTP/2. The stream must implement Rokio's AsyncRead and AsyncWrite.
The caller owns the connection and its lifetime. Drop the future and
close the stream together on timeout. The adapter releases the nghttp2
session and aborts outstanding tasks when the future is dropped.

The [example](tests.rt) listens on an ephemeral loopback port for
cleartext HTTP/2 prior knowledge. It serves one connection at a time
with a ten-second timeout. Requests on a connection run concurrently.
Use the matching Rokio checkout and the Linux x86-64 nghttp2 development
library. From the Raxum root, run the following commands in Bash.

```bash
set -e
out=$(mktemp -d)
objects=()
while read -r name root deps; do
    args=(--library-crates core,os --crate-name "$name")
    for dep in $deps; do
        args+=(--interface "$out/$dep.rti" --codegen-interface "$out/$dep.rtc")
    done
    rattle interface "${args[@]}" --output "$out/$name.rti" --codegen-output "$out/$name.rtc" "$root"
    rattle bodies "${args[@]}" --output "$out/$name.b" "$root"
    objects=("$out/$name.b" "${objects[@]}")
done < http2/manifest
rattle object --crate-name app -O3 --whole-program --output "$out/app.o" "${objects[@]}"
rattle imports --crate-name app --output "$out/imports.o" "$out/app.o"
cc "$out/imports.o" -lnghttp2 -o "$out/image"
rattle link --unproved --crate-name app --output "$out/server" --image "$out/image" "$out/app.o"
"$out/server"
```

Set `PORT` to the first line printed. Use curl with HTTP/2 support.

```bash
curl --http2-prior-knowledge -i "http://127.0.0.1:$PORT/health"
curl --http2-prior-knowledge --data-binary 'hello' "http://127.0.0.1:$PORT/echo"
```

Expect HTTP/2 status 200 with bodies `ok` and `hello`. The example also
exposes `/slow` and returns 404 for missing routes. The echo handler
copies at most 1,024 bytes. The transport accepts 4,096 body bytes and
a 4,096-byte translated request head. It advertises eight concurrent
streams. The response builder holds 2,048 bytes including headers.

nghttp2 handles the client preface, HPACK, frame validation, flow control
and stream resets. The adapter converts ordinary requests to the existing
buffered Request model and removes connection-specific response headers.
Stream resets discard late replies. An already running handler may finish
after a reset. The adapter has no TLS negotiation, h2c upgrade, extended
CONNECT, trailer support or streaming bodies. All callbacks run inside
the nghttp2 memory API. This foreign code build has no formal verification.
