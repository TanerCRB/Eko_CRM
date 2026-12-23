# EKO-2-05 — Open login transactions per client address, refused login start, proxy body limit — ADR-0003, ADR-0004 and ADR-0005 addendum draft — 2026-12-23

**Status:** Draft — pending approval
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". Once accepted, each section of
"Addendum text" is appended to its ADR as a dated addendum; this file is never edited into an
ADR's accepted text. -->

## Context

EKO-2-01 (#21) caps open login transactions at `OPEN_LOGIN_TRANSACTION_LIMIT = 1000` (rows created
in the last 10 minutes; Security Auditor B-01). The cap is global, so one anonymous client sending
about 1.7 `GET /api/auth/login` requests per second keeps it full and every new staff login is
refused (B-03, Medium). The human accepted B-03 on 2026-11-14 as exception `EKO-2-01/B-03`, on the
condition that #170 blocks go-live of `<app-host>` to the internet (blocks again 2027-01-15).

Three further items are part of the same task:

- a refused login start answers the browser with a raw English JSON body as a top-level page
  (#170, Reviewer R-08);
- nothing limits a request body's size before the backend reads it (#196);
- the session read answers 500 when the token's name holds a lone surrogate (#242).

The human chose, on 2026-12-23, **option A** below and the limit of 60 open transactions per
address.

## Options for the per-address limit

| Option | What it costs | What it leaves |
|---|---|---|
| **A. Backend, counted in `login_transaction` (chosen)** | Revision `0019`: one nullable column holding a keyed digest of the client address, one index; a new personal-data use (PD-S2, below) | Works across uvicorn workers and processes; no third-party code in the internet-facing entry point |
| B. Proxy, `caddy-ratelimit` module | A custom Caddy build (`xcaddy`) and a third-party module in the entry point (an ADR-0004 supply-chain change); in-memory, per proxy process | No personal data in the database |
| C. No limit; `<app-host>` reachable only from the company network or VPN | A deployment restriction | Reps in the field could not log in from their phones |

## Decision

1. **Open login transactions per client address.** A login start is refused when the client
   address already holds `OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT = 60` open (unexpired,
   unconsumed) login transactions. The global cap of 1000 stays. One address can then hold at most
   6% of the cap; filling it takes at least 17 addresses. An office behind one address keeps about
   fifty staff starting logins together within the limit.
2. **Which address.** `proxy` is the only published entry point (ADR-0004 *HTTPS exposure*). Its
   `reverse_proxy` sets `X-Forwarded-For` to the connection's address and replaces any value the
   client sent, because no listener configures `trusted_proxies` or `client_ip_headers`. The backend
   counts the last element of that header, and the connection's peer only when the header is
   absent. An IPv6 client is counted per /64; an IPv4-mapped IPv6 address counts as its IPv4
   address. A value that is not an IP address is not counted per address: such a start counts only
   against the global cap.
3. **What is stored.** `login_transaction.client_key` holds HMAC-SHA256 of the counted address
   under a key derived from the session encryption key for this one purpose. The address itself is
   never stored, logged or returned. The digest cannot be reversed by enumerating the IPv4 space
   without the key. The column is nullable: existing rows and a start with no counted address keep
   null.
4. **A refused login start.** A start refused at either limit, or with session storage
   unavailable, answers `303` to the SPA's failure page `/logowanie-nieudane`, sets no cookie and
   creates no transaction, as a refused callback already does. The failure page names both causes.
5. **The proxy's body limit.** The application site cuts a request body for `/api/*` at
   `max_size 2112KiB`, 64 KiB above the backend's own `REQUEST_BODY_LIMIT` of 2 MiB, before
   `reverse_proxy /api/*`. The backend's 413 stays the answer a valid client meets. A body past the
   proxy's limit is answered 413 by Caddy and never reaches the backend whole.
6. **The session read's name.** `GET /api/auth/session` sends a token name UTF-8 cannot encode (a
   lone surrogate) as `null`, matching the display-name copy's A-11 rule. Every other name is sent
   unchanged.

## Controls

| Identifier | Control | Carrier |
|---|---|---|
| ADR-0003-C59 | With real PostgreSQL and the shipped `create_app()`: an address holding 59 open transactions starts a login; at 60 and 61 it is sent to the failure page with no cookie and no new row; another address still starts a login; transactions older than the validity and rows with no address do not count; the last `X-Forwarded-For` element is counted; IPv6 per /64; the stored key is the keyed digest, never the address; unavailable storage at the start goes to the failure page | `backend/tests/runtime/eko201/test_eko205_login_start_limit.py`, `backend/tests/unit/test_eko205_counted_address.py` |
| ADR-0003-C60 | In the pinned Caddy base image, the shipped application site's `request_body /api/*` block passes a body of exactly `max_size` to the upstream whole and answers 413 one byte past it (with a `Content-Length` and chunked); a client-sent `X-Forwarded-For` is replaced; statically, the block stands in the application site's route before `reverse_proxy /api/*`, within 128 KiB above the backend's limit, and no proxy configuration trusts a forwarded address | `backend/tests/runtime/test_eko205_proxy_body_limit.py`, `backend/tests/static/test_eko205_proxy_body_limit_placement.py` |
| ADR-0003-C61 | The session read answers 200 with `name: null` for a token name holding a lone surrogate, and the name unchanged for an encodable one (U+0000 and non-ASCII letters included) | `backend/tests/runtime/eko201/test_eko205_login_start_limit.py` |

## Residual risk

- **Many addresses.** A caller with 17 or more addresses (a botnet) can still fill the global cap.
  The limit raises the cost; it does not remove the attack.
- **IPv6 allocations larger than /64.** If `proxy` is reachable over IPv6, one holder of a /48
  (free tunnel brokers, many VPS and residential allocations, a 6to4 prefix for one IPv4 address)
  has 65,536 /64s, so counting per /64 is cheap to bypass. Whether the production host publishes an
  IPv6 address is settled by EKO-1-08; if it does, a second count per /48 with a larger limit is
  added before go-live (follow-up issue).
- **The address `proxy` sees must be the client's.** A load balancer, a userland port proxy or a
  NAT gateway in front of `proxy` makes every caller arrive from one address: all staff then share
  one counter and 60 abandoned starts lock everyone out for up to 10 minutes. EKO-1-08 records that
  external clients' own addresses reach `proxy`; if a trusted load balancer is ever placed in front,
  `trusted_proxies` and `client_ip_headers` are configured on `proxy` and this decision is revisited
  (the static check that no listener trusts a forwarded address then changes with it).
- **Concurrent starts.** The count and the insert are separate statements, so a burst of
  concurrent starts from one address can overshoot the limit by the number of starts in flight
  before the first commit (bounded by the workers' thread and connection pools). Each later start
  is refused while the count stays at or above the limit. The global cap has had the same property
  since EKO-2-01.
- **Shared addresses.** Staff behind one carrier-grade NAT share an address with strangers.
  Someone holding 60 open transactions from it locks them out for up to 10 minutes.
- **Internal callers.** Every service on the composition's default network can reach
  `backend:8000` directly and set `X-Forwarded-For` to any value. These services are inside the
  operator trust tier (ADR-0004). A network split that leaves only `proxy` able to reach the backend
  is out of scope here.
- **The body limit is a second layer.** The backend's own limit answers first in the composition.
  The proxy's limit matters only if the backend's limit is removed or raised, and it lets up to
  `max_size` bytes reach the backend before it cuts the stream.
- **Backups.** A backup taken within the hour holds `client_key` for the backup's own retention
  (ADR-0005 *Retention*, backups). Whoever holds both a backup and the session key can recover an
  IPv4 address from its digest by trying all 2^32 addresses.

## Addendum text

### ADR-0003 — addendum 2026-12-23 (EKO-2-05): open login transactions per client address

A login start is refused when the client address holds `OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT
= 60` open login transactions, in addition to the global cap of 1000 (EKO-2-01 B-01). The address
is the last `X-Forwarded-For` element `proxy` sets, or the connection's peer when the header is
absent, with IPv6 counted per /64. A refused start, and one whose session storage is unavailable,
answers 303 to `/logowanie-nieudane` with no cookie and no transaction. The session read sends a
token name UTF-8 cannot encode as null. No proxy listener trusts a forwarded address. Controls
ADR-0003-C59..C61.

### ADR-0004 — addendum 2026-12-23 (EKO-2-05): the proxy's request-body limit

The application site cuts `/api/*` request bodies at `max_size 2112KiB`, before `reverse_proxy
/api/*`, within 128 KiB above the backend's `REQUEST_BODY_LIMIT`. The backend's 413 remains the
answer a valid client meets.

### ADR-0005 — addendum 2026-12-23 (EKO-2-05): a keyed digest of the client address

`login_transaction.client_key` is PD-S2: HMAC-SHA256 of the client address a login start came
from, under a key derived from the session encryption key, never the address itself. It is
deleted with its row within `LOGIN_TRANSACTION_RETENTION` (one hour from creation); a backup taken
in that hour keeps it for the backup retention. It is never
logged or returned. ADR-0005's statement that login transactions hold no personal data applies to
every other column of the table.
