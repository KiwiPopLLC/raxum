# Inventory over HTTP

Read a stock level through a local HTTP API. The [server](main.rt)
matches a Raxum route, checks a numeric SKU, and sends a bound int4
parameter through Rokio Postgres. A [formatter](formatter.rt) derives
Ravel serialization and writes JSON for Raxum to frame.

The programs need different cores. Rokio uses a custom task context.
Ravel JSON uses the upstream core. The server sends two bytes (SKU,
count) down a dedicated pipe and reads one JSON line of at most 96
bytes back. Only these two trusted processes should own the pipes.
A partial frame is fatal. The formatter blocks the one server task.
Run this serial example on an isolated development machine.

## Build

Use the [suite layout](../../docs) with the precompiled compiler on
PATH. Run in Bash from the Raxum directory. The database commands
need PostgreSQL server and client tools on PATH and an unprivileged user.
The integration was exercised on PostgreSQL 17.

```bash
set -eo pipefail
run=$(mktemp -d)
for part in inventory formatter; do
  mapfile -t inputs < <(sed 's/ /=/;s/ /,/g' "crates-$part")
  rattle build --unproved --library-crates core,os --crate-name app \
    --output "$run/$part" "${inputs[@]}"
done
printf '\007\014' | "$run/formatter"
```

Expect `{"sku":7,"stock":12,"available":true}`. A single byte followed
by EOF exits 1. These example binaries have no proof.

## Run a disposable database

Keep the same Bash session. The server uses a private Unix socket, no
TCP listener and no password. Use an empty cluster owned by your user.
Never point this demo at a database with real data.

```bash
db="$run/db"
initdb -D "$db" -U postgres --auth-local=trust --auth-host=reject --no-locale
pg_ctl -D "$db" -l "$db/test.log" -o "-k $db -h '' -p 5432" -w start
cleanup_inventory() {
  if [[ -n ${server:-} ]]; then
    kill "$server" 2>/dev/null || true
    wait "$server" || true
  fi
  exec 3<&- 4>&-
  pg_ctl -D "$db" -m fast -w stop
}
trap cleanup_inventory EXIT
psql -v ON_ERROR_STOP=1 -U postgres -h "$db" -d postgres <<'SQL'
CREATE TABLE inventory (
  sku int PRIMARY KEY CHECK (sku BETWEEN 1 AND 255),
  stock int NOT NULL CHECK (stock BETWEEN 0 AND 255)
);
INSERT INTO inventory VALUES (7,12),(8,0),(255,255);
SQL
coproc JSON { "$run/formatter"; }
exec 3<&"${JSON[0]}" 4>&"${JSON[1]}"
"$run/inventory" "$db/.s.PGSQL.5432" <&3 >&4 &
server=$!
```

## Exercise the endpoint

Port 18081 must be free. The socket path must fit 107 bytes.
A request read or database lookup times out after two seconds.
The server opens a new local connection for each valid SKU.

```bash
base=http://127.0.0.1:18081/stock
curl -fsS -w '\n' --retry 3 --retry-connrefused "$base/7"
curl -fsS -w '\n' "$base/8"
for id in 0 256 abc 12; do
  curl -sS -o /dev/null -w '%{http_code}\n' "$base/$id"
done
curl -sS -X POST -o /dev/null -w '%{http_code}\n' "$base/7"
psql -U postgres -h "$db" -d postgres -c 'UPDATE inventory SET stock = 19 WHERE sku = 7'
curl -fsS "$base/7"
cleanup_inventory
trap - EXIT
```

SKU 7 changes from 12 to 19 without restarting. SKU 8 has zero stock
and `available` is false. Expect 400 for invalid IDs, 404 for a missing
row and 405 for POST. A database failure returns 500 without database
details. After shutdown the temporary directory in `$run` contains only
the demo binaries and disposable cluster.
