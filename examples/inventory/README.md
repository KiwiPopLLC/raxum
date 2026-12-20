# Inventory over HTTP

The [server](main.rt) uses all eight libraries in one Rattle program.
Rally parses the socket argument. Rokio serves loopback requests and
Raxum validates the route. Rokio Postgres binds a SKU and fetches an
optional row. Ravel and Ravel JSON serialize the typed response.
Rift labels lookup errors and Rastro writes JSON events to stderr.
Only a validated SKU and a static event name reach the log.

This is a serial example for a disposable database. It has no client
authentication. A blocked stderr write can delay the next request.

## Build

Use the [suite layout](../../docs) with all eight library checkouts
on main and precompiled Rattle 3237c1496 on PATH. Run in Bash from the
Raxum directory as an unprivileged user. Place PostgreSQL server and
client tools on PATH. The example was tested with PostgreSQL 17.

```bash
set -eo pipefail
run=$(mktemp -d /tmp/inventory.XXXXXXXX)
mapfile -t inputs < <(sed 's/ /=/;s/ /,/g' crates-inventory)
rattle build --unproved --library-crates core,os --crate-name app \
  --output "$run/inventory" "${inputs[@]}"
```

This build checks no proof. The temporary directory has a short name
so the absolute socket path fits Rally's 48-byte text value.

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
"$run/inventory" "$db/.s.PGSQL.5432" &
server=$!
```

## Exercise the endpoint

Port 18081 must be free. The socket path must fit 48 bytes.
A request read or database lookup times out after two seconds.
The serial server uses one pooled Unix socket. A checkout tests the idle
connection before sending SQL. Release resets the session with `DISCARD ALL`.
SIGINT or SIGTERM stops acceptance after the current request finishes.

```bash
base=http://127.0.0.1:18081/stock
curl -fsS -w '\n' --retry 3 --retry-connrefused "$base/7"
curl -fsS -w '\n' "$base/8"
for id in 0 256 abc 12; do
  curl -sS -o /dev/null -w '%{http_code}\n' "$base/$id"
done
curl -sS -X POST -o /dev/null -w '%{http_code}\n' "$base/7"
psql -U postgres -h "$db" -d postgres -c 'UPDATE inventory SET stock = 19 WHERE sku = 7'
curl -fsS -w '\n' "$base/7"
pg_ctl -D "$db" -m fast -w stop
curl -sS -o /dev/null -w '%{http_code}\n' "$base/7"
pg_ctl -D "$db" -l "$db/test.log" -o "-k $db -h '' -p 5432" -w start
curl -fsS -w '\n' "$base/7"
kill -TERM "$server"
wait "$server"
server=''
cleanup_inventory
trap - EXIT
```

SKU 7 changes from 12 to 19 without restarting. SKU 8 has zero stock
and `available` is false. Expect 400 for invalid IDs, 404 for a missing
row and 405 for POST. A database failure returns 500 without database
details. The next lookup after the database restarts returns 19. The
server exits successfully on SIGTERM and closes its pool. After shutdown
the temporary directory in `$run` contains only the demo executable and
disposable cluster.
