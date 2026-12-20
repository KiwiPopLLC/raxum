# Rattle libraries

Eight libraries for building and testing Rattle applications on x86-64 Linux.
The first coordinated release is **v0.1.0-preview.1**. Ravel and Ravel JSON
have beta APIs. The other six libraries are developer previews. Expect
breaking changes. Use trusted local data and disposable services.

[Install](#install) · [API reference](#api-reference) · [Inventory service](#inventory-service) · [Verification](#verification) · [Contribute](#contribute) · [License](#license)

## Install

Start in an empty directory with Bash, Git, curl, tar and an AVX2-capable
Linux machine. This uses the [unofficial precompiled Rattle compiler](https://github.com/Abreto/rattle-prebuilt/releases/tag/build-3237c1496).
Verify its archive before extracting and keep the notices beside the binary.
The compiler itself is a research preview.

```bash
set -eo pipefail
grep -qw avx2 /proc/cpuinfo
archive=rattle-3237c1496-x86_64-linux.tar.gz
curl -fsSL -o "$archive" "https://github.com/Abreto/rattle-prebuilt/releases/download/build-3237c1496/$archive"
echo "5839afeabfed76712ef7ad3cb74ba0469b19f2681ea384dd570c9beedfcd43fc  $archive" | sha256sum -c -
mkdir toolchain
tar -xzf "$archive" -C toolchain
echo 'f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  toolchain/rattle' | sha256sum -c -
export PATH="$PWD/toolchain:$PATH"
```

Clone the standard core at the exact compiler revision. Place all repositories
side by side so the whitespace-separated crate manifests can find their dependencies.

```bash
git init -q rattle
git -C rattle fetch --depth=1 https://github.com/anthropics/rattle.git 3237c1496bb7566637d2bacf51c67d8c984d4e56
git -C rattle checkout -q --detach FETCH_HEAD
for lib in ravel ravel-json rokio rokio-postgres raxum rift rally rastro; do
  git clone --depth=1 --branch v0.1.0-preview.1 "https://github.com/KiwiPopLLC/$lib.git" "$lib"
done
```

### Run the first test

Build the JSON tests. Each manifest line names a crate, its source root
and its direct dependencies. The app exits zero on success. The build
prints a warning because this step skips proofs.

```bash
(
  cd ravel-json
  mapfile -t inputs < <(sed 's/ /=/;s/ /,/g' crates)
  rattle build --unproved --library-crates core --crate-name app --output ../json-tests "${inputs[@]}"
  ../json-tests
)
```

Use `core,os` for manifests that list an `os` crate. Keep the supplied
core paths. Ravel needs upstream conversions and arrays. Rokio supplies
its own task context, so the two cores cannot share a binary in this preview.

## API reference

Follow a library name for the full guide. Each source link opens its public
crate root at the preview tag. Examples use Rattle's explicit storage,
ownership and error handling.

| Library | Public API | Usage | Example |
| --- | --- | --- | --- |
| [Ravel](https://github.com/KiwiPopLLC/ravel/tree/v0.1.0-preview.1) | [`Serialize, Deserialize`](https://github.com/KiwiPopLLC/ravel/blob/v0.1.0-preview.1/src/lib.rt) | Derive named structs or enums. Field order controls output. Missing required fields fail decoding. | [Example](https://github.com/KiwiPopLLC/ravel/blob/v0.1.0-preview.1/tests/derive.rt) |
| [Ravel JSON](https://github.com/KiwiPopLLC/ravel-json/tree/v0.1.0-preview.1) | [`parse_bytes, to_writer`](https://github.com/KiwiPopLLC/ravel-json/blob/v0.1.0-preview.1/src/lib.rt) | Parse one value into owned storage or write to a caller buffer. Use only the returned byte count. | [Example](https://github.com/KiwiPopLLC/ravel-json/blob/v0.1.0-preview.1/tests/runtime.rt) |
| [Rokio](https://github.com/KiwiPopLLC/rokio/tree/v0.1.0-preview.1) | [`block_on, MultiThread`](https://github.com/KiwiPopLLC/rokio/blob/v0.1.0-preview.1/src/lib.rt) | Drive a future on the current thread or submit independent jobs to a worker pool. Await handles for completion. | [Example](https://github.com/KiwiPopLLC/rokio/blob/v0.1.0-preview.1/tests/workers.rt) |
| [Rokio Postgres](https://github.com/KiwiPopLLC/rokio-postgres/tree/v0.1.0-preview.1) | [`Config, Client, Params`](https://github.com/KiwiPopLLC/rokio-postgres/blob/v0.1.0-preview.1/src/lib.rt) | Bind typed parameters and read rows. Use an explicit native connector for TLS. Default connections use plaintext. | [Example](https://github.com/KiwiPopLLC/rokio-postgres/blob/v0.1.0-preview.1/tests/unix.rt) |
| [Raxum](https://github.com/KiwiPopLLC/raxum/tree/v0.1.0-preview.1) | [`Router, Request, Response`](https://github.com/KiwiPopLLC/raxum/blob/v0.1.0-preview.1/src/lib.rt) | Validate routes before serving. Match a numeric handler and preserve the request method when framing a response. | [Example](https://github.com/KiwiPopLLC/raxum/tree/v0.1.0-preview.1/examples/inventory) |
| [Rift](https://github.com/KiwiPopLLC/rift/tree/v0.1.0-preview.1) | [`field, parse_u32, render`](https://github.com/KiwiPopLLC/rift/blob/v0.1.0-preview.1/src/lib.rt) | Attach a borrowed label while retaining the typed cause and byte offset. Pass bounded output storage to render. | [Example](https://github.com/KiwiPopLLC/rift/blob/v0.1.0-preview.1/tests/main.rt) |
| [Rally](https://github.com/KiwiPopLLC/rally/tree/v0.1.0-preview.1) | [`builder::Command, serve`](https://github.com/KiwiPopLLC/rally/blob/v0.1.0-preview.1/src/lib.rt) | Build a command tree or parse typed server options with bounded names and values. | [Example](https://github.com/KiwiPopLLC/rally/blob/v0.1.0-preview.1/tests/main.rt) |
| [Rastro](https://github.com/KiwiPopLLC/rastro/tree/v0.1.0-preview.1) | [`Memory, Span, Dispatch`](https://github.com/KiwiPopLLC/rastro/blob/v0.1.0-preview.1/src/lib.rt) | Propagate an explicit span across a poll. A full memory subscriber rejects further events. | [Example](https://github.com/KiwiPopLLC/rastro/blob/v0.1.0-preview.1/tests/main.rt) |

## Inventory service

On main the [single-process example](../examples/inventory) uses all
eight libraries with the upstream core. Use sibling checkouts of main
for that walkthrough. The instructions below describe the tagged release.

The [inventory walkthrough](https://github.com/KiwiPopLLC/raxum/tree/v0.1.0-preview.1/examples/inventory)
builds two programs and starts a disposable PostgreSQL database. Raxum
matches a request on loopback. Rokio Postgres binds the SKU to an int4
query over a private Unix socket. A separate Ravel JSON process formats
the result. This small serial server uses blocking pipes between the two
cores. It has no client authentication.

```http
GET /stock/7 HTTP/1.1
Host: 127.0.0.1:18081
```

```json
{"sku":7,"stock":12,"available":true}
```

Change stock in SQL and fetch again. The walkthrough also covers invalid
input, unknown items and unsupported methods.

## Verification

All default Rattle test programs compiled and exited zero. The table
lists separate AnTT theorem and typing results at compiler revision
`3237c1496`. Each result assumes its dependencies' contracts. A focused
result applies only to the selected declarations. A full library check
still excludes the compiler, executable and underlying dependencies.

| Library | Compiled checks | AnTT scope | Limits |
| --- | --- | --- | --- |
| Ravel | Data model and derives | Focused · Selected borrowed views, field handling, numeric conversions, visitors and standard types. | Raw storage operations in growing containers remain open. Bound input size and check allocation errors. |
| Ravel JSON | Adapter tests and JSONTestSuite | Full · Whole library theorem and typing against core and Ravel contracts. | Ravel storage, resource exhaustion and the executable remain outside this result. Constrain untrusted input before parsing. |
| Rokio | Smoke, I/O, workers, channels, timers and IPv4/IPv6 loopback | Focused · Worker rotation, network parsing, selected I/O bounds, path lengths and synchronization decisions. | Task lifetimes, interleavings, OS calls and raw memory remain open. Use trusted tasks and local sockets. |
| Rokio Postgres | Protocol, Unix sockets, TLS, SCRAM-PLUS, fallback and cancellation | Focused · Session and configuration decisions, selected wire, array and pipeline bounds, native mechanism selection. | The default connection is unencrypted. OpenSSL, authentication, protocol traces and peer behavior remain outside the proof. |
| Raxum | Router, service, JSON adapter and live inventory example | Focused · HTTP token classification, ASCII case conversion and hexadecimal digit decoding. | The parser, middleware, transport and service are outside the proof. The runtime and JSON adapters need separate cores. |
| Rift | Typed causes and bounded formatting | Focused · Checked decimal accumulation, unsigned parsing and downcasts. | Rendering, argument formatting and chain traversal still have open obligations. |
| Rally | Command builder and server parser | Focused · Separator and label validation. | The full command parser, help generation and process input remain outside these checks. |
| Rastro | Spans and events | Focused · Memory and field lengths and span equality. | Dispatcher raw pointers, subscriber behavior and formatted output remain outside these checks. |

The [JSONTestSuite corpus](https://github.com/nst/JSONTestSuite/tree/1ef36fa01286573e846ac449e8683f8833c5b26a/test_parsing)
passed all 95 required accepts and 188 required rejects. Another 35 inputs
have implementation-defined behavior and are excluded from that pass count.

### Repeat the checks

In a library repository open **Actions → Rattle preview → Run workflow**
on the release commit or branch. The [pinned shared workflow](https://github.com/KiwiPopLLC/rokio/blob/cee9039ec69b615afc31538409440a3ef14ff511/.github/workflows/verify.yml)
lists the manifests and exact theorem selectors. It verifies the toolchain
checksum, builds and runs programs, checks the logic, generates contracts,
then checks the selected theorems and their typing. The inventory job also runs the documented HTTP walkthrough. The JSON corpus and
native database tests above were additional local release checks. For
PostgreSQL fixture setup see the [client guide](https://github.com/KiwiPopLLC/rokio-postgres/tree/v0.1.0-preview.1#tests).

## Contribute

Use the relevant library's issue tracker for reproducible bugs. Include
the compiler revision, manifest and synthetic input. See the
[contributing guide](https://github.com/KiwiPopLLC/raxum/blob/v0.1.0-preview.1/CONTRIBUTING.md)
and [security policy](https://github.com/KiwiPopLLC/raxum/blob/v0.1.0-preview.1/SECURITY.md)
before sharing reports. Keep vulnerability details private.

## License

All eight libraries use the [Apache License, Version 2.0](https://github.com/KiwiPopLLC/raxum/blob/main/LICENSE)
(`Apache-2.0`), the same license as [Rattle](https://github.com/anthropics/rattle/blob/main/LICENSE).
The original `v0.1.0-preview.1` archives predate the addition of the license files.
Each repository now includes a root `LICENSE` on `main`. The bootstrap cores
also carry upstream attribution in the notices for
[Rokio](https://github.com/KiwiPopLLC/rokio/blob/main/NOTICE),
[Rift](https://github.com/KiwiPopLLC/rift/blob/main/NOTICE) and
[Rally](https://github.com/KiwiPopLLC/rally/blob/main/NOTICE).
