# EKO-5-01 runtime evidence

Local evidence for EKO-5-01 (#328), "Let a rep link and relink their Google account". Every value
recorded here is synthetic. A local run proves nothing about a shared or production environment.

| File | What it records | State |
|---|---|---|
| [`composition-settings-2026-12-04.md`](composition-settings-2026-12-04.md) | `backend` and `worker` start with the four calendar settings, each refuses to start without one, and no other service or container holds them. | Recorded, synthetic values only. |
| This file, [*G-3: the real-Google consent run*](#g-3-the-real-google-consent-run-recorded) | The procedure for the dated run against the human's Google Cloud testing project. | Procedure. |
| [`google-consent-2026-12-06.md`](google-consent-2026-12-06.md) | G3-1..G3-4 run against the real Google client with one consumer Gmail test account: exactly `calendar.events.owned` granted and shown (ADR-0006 *Scope* / A-4 settled), relink gives a new refresh token, unlink revokes at Google, a revoked grant reaches the reconnect notice. | **Recorded** 2026-12-06. |

## The local environment file with the real Google values

The real Google client reaches the local composition through **one** environment file:
`.env.eko-dev` at the root of the task worktree (`E:/GitHub/Eko_CRM-EKO-5-01/.env.eko-dev`). It
is the existing development file that `scripts/dev-env.sh` writes, kept inside the checkout instead
of `../eko-dev.env`, so that git ignores it.

- `.gitignore` line 45 (`.env*`) ignores it. `git check-ignore -v --no-index .env.eko-dev` answers
  `.gitignore:45:.env*	.env.eko-dev`, exit 0. The contrast, `compose.yaml`, gives exit 1.
- The `.dockerignore` files exclude `.env*` from every build context (ADR-0004-C9). The image build
  contexts are `backend/`, `frontend/`, `proxy/`, `backup/` and `identity/`, so the file is outside
  all of them anyway.
- Compose loads it only when it is named with `--env-file`. It is not `.env`, the one name Compose
  reads by itself.
- `scripts/keycloak-bootstrap.sh` takes the same file, so the bootstrap and the composition always
  see the same values.

The secret must never appear in chat, an Issue, a pull request, the repository, a terminal log or
this directory. The steps below never print it. Do not run `docker compose config` unfiltered with
this file, and do not run `cat .env.eko-dev`: both print every value.

### Steps for the human (Git Bash, in `E:/GitHub/Eko_CRM-EKO-5-01`)

1. **Write the file of synthetic values.** This writes every variable `compose.yaml` requires,
   including a fresh local `GOOGLE_TOKEN_ENCRYPTION_KEY` and synthetic Google client values:

   ```bash
   bash scripts/dev-env.sh .env.eko-dev
   ```

   The script refuses to overwrite an existing file. The defaults give
   `APP_ORIGIN=https://localhost:8443`, so the backend's redirect URI is
   `https://localhost:8443/google-link/callback`, the one registered on the Web OAuth client. Keep
   `APP_HOST=localhost` and `PROXY_HTTPS_PORT=8443` as written.

2. **Put in the real client id and secret from the JSON file.** Replace
   `<path to the client JSON>` with the path to the JSON file Google gave you, which is outside the
   repository. The script reads the file and rewrites the two lines in place. It prints only the
   names it wrote and whether the redirect URI is registered, never a value:

   ```bash
   py.exe -I - "<path to the client JSON>" .env.eko-dev <<'EOF'
   import json, pathlib, sys
   web = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))["web"]
   env = pathlib.Path(sys.argv[2])
   # The environment file's name -> the key in Google's JSON.
   wanted = dict(zip(("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET"),
                     ("client_id", "client_secret")))
   keep = [line for line in env.read_text(encoding="utf-8").splitlines()
           if line.split("=", 1)[0] not in wanted]
   keep += [f"{name}={web[key]}" for name, key in wanted.items()]
   env.write_text("\n".join(keep) + "\n", encoding="utf-8", newline="\n")
   registered = "https://localhost:8443/google-link/callback" in web.get("redirect_uris", [])
   print("written:", ", ".join(wanted))
   print("redirect URI registered:", registered)
   EOF
   ```

   If it prints `redirect URI registered: False`, register the URI on the client before step 5.

3. **The token encryption key** is already in the file: step 1 drew it from `/dev/urandom` on this
   machine (URL-safe base64 of 32 bytes, unpadded). It is a local key of its own and is never the
   session key. To replace it with a new one, again without printing it:

   ```bash
   name=GOOGLE_TOKEN_ENCRYPTION_KEY
   sed -i "/^${name}=/d" .env.eko-dev
   printf '%s=%s\n' "$name" \
     "$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\r\n')" >> .env.eko-dev
   ```

   Replacing the key makes every stored refresh token undecryptable, so each link becomes
   "access lost" until the rep relinks (ADR-0006 *Secrets*).

4. **Check the file without showing values:**

   ```bash
   git check-ignore -v .env.eko-dev                  # must print .gitignore:45:.env*  .env.eko-dev
   git status --porcelain -- .env.eko-dev            # must print nothing
   grep -c '^GOOGLE_' .env.eko-dev                   # must print 3
   grep -q '^GOOGLE_OAUTH_CLIENT_ID=.*\.apps\.googleusercontent\.com$' .env.eko-dev && echo real-client-id
   ```

5. **Start the development profile with it, Keycloak last.** Every service except `keycloak`
   comes up first; then the bootstrap script starts Keycloak for the first time itself:

   ```bash
   docker compose --env-file .env.eko-dev --profile dev down -v --remove-orphans   # only if a run already started keycloak
   docker compose --env-file .env.eko-dev --profile dev build keycloak
   docker compose --env-file .env.eko-dev --profile dev up --build --wait \
     proxy frontend backend migrate worker postgres backup mailcatcher
   bash scripts/keycloak-bootstrap.sh .env.eko-dev                                # ends with "public listener open", exit 0
   ```

   This is the order the runtime harness uses (`prepare` and then `run_bootstrap` in
   `backend/tests/runtime/keycloak_client.py`). **Do not run a plain `up` of every service before
   the first bootstrap.** A plain `up` starts `keycloak` without `KC_BOOTSTRAP_ADMIN_*`, because
   `compose.yaml` does not pass them. Keycloak then creates the master realm on the empty
   database with no temporary administrator. Keycloak creates that administrator only when it
   creates the master realm, so the bootstrap's later restart with `KC_BOOTSTRAP_ADMIN_*` adds
   none. The bootstrap then fails with `Keycloak POST /realms/master/protocol/openid-connect/token:
   HTTP 400` (`invalid_grant`). Recovery: `down -v` and the sequence above. After the first
   successful bootstrap, a plain `up` plus a rerun of the bootstrap is the supported restart path:
   the script detects the existing volume.

5a. **Create the synthetic rep** `eko501-rep`, with the client role `rep` of `eko-backend`. This
   follows `Realm.create_account` in `backend/tests/runtime/eko202_live.py`: the break-glass
   account creates the user through Keycloak's admin API, from inside the `backend` container.
   Pick a password at least 12 characters long (the realm's policy), keep it in a file outside
   the repository, and pass it by name only:

   ```bash
   printf 'Eko501-%s\n' "$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')" > ../eko501-rep-password.txt
   ( set -a; . ./.env.eko-dev; set +a
     export EKO501_REP_PASSWORD="$(tr -d '\r\n' < ../eko501-rep-password.txt)"
     docker compose --env-file .env.eko-dev --profile dev exec -T \
       -e EKO112_BREAKGLASS_ONE_PASSWORD -e EKO501_REP_PASSWORD backend python - <<'PY'
   """Create (or reset) one synthetic rep in realm `eko`, holding the `rep` role of client
   `eko-backend`, through the master break-glass account, the way tests/runtime/eko202_live.py does.

   Runs inside the backend container (Keycloak at http://keycloak:8080). Reads the break-glass
   password and the rep's password from its environment; prints status words only, never a value.
   """

   import os
   import sys

   import httpx

   BASE = "http://keycloak:8080"
   USERNAME = "eko501-rep"
   BREAKGLASS = "eko112-breakglass-one"


   def main() -> int:
       with httpx.Client(base_url=BASE, timeout=20) as http:
           token_answer = http.post(
               "/realms/master/protocol/openid-connect/token",
               data={
                   "grant_type": "password",
                   "client_id": "admin-cli",
                   "username": BREAKGLASS,
                   "password": os.environ["EKO112_BREAKGLASS_ONE_PASSWORD"],
               },
           )
           print("master token:", token_answer.status_code)
           if token_answer.status_code != 200:
               return 1
           headers = {"Authorization": "Bearer " + token_answer.json()["access_token"]}
           admin = "/admin/realms/eko"
           found = http.get(
               f"{admin}/users", params={"username": USERNAME, "exact": "true"}, headers=headers
           ).json()
           if not found:
               created = http.post(
                   f"{admin}/users",
                   headers=headers,
                   json={
                       "username": USERNAME,
                       "email": f"{USERNAME}@example.org",
                       "firstName": "EKO501",
                       "lastName": "Synthetic Rep",
                       "enabled": True,
                       "emailVerified": True,
                   },
               )
               print("create user:", created.status_code)
               found = http.get(
                   f"{admin}/users", params={"username": USERNAME, "exact": "true"}, headers=headers
               ).json()
           else:
               print("create user: already exists")
           user_id = found[0]["id"]
           reset = http.put(
               f"{admin}/users/{user_id}/reset-password",
               headers=headers,
               json={"type": "password", "value": os.environ["EKO501_REP_PASSWORD"], "temporary": False},
           )
           print("set password:", reset.status_code)
           [client] = http.get(
               f"{admin}/clients", params={"clientId": "eko-backend"}, headers=headers
           ).json()
           role = http.get(f"{admin}/clients/{client['id']}/roles/rep", headers=headers).json()
           mapped = http.post(
               f"{admin}/users/{user_id}/role-mappings/clients/{client['id']}",
               headers=headers,
               json=[role],
           )
           print("map client role rep:", mapped.status_code)
           held = http.get(
               f"{admin}/users/{user_id}/role-mappings/clients/{client['id']}", headers=headers
           ).json()
           print("client roles held:", sorted(r["name"] for r in held))
           ok = reset.status_code == 204 and mapped.status_code == 204
       return 0 if ok else 1


   if __name__ == "__main__":
       sys.exit(main())
   PY
   )
   ```

   Expected output: `master token: 200`, `create user: 201` (or `already exists`),
   `set password: 204`, `map client role rep: 204`, `client roles held: ['rep']`. A rerun resets
   the password and keeps the role.

   **First login:** at `https://localhost:8443/`, sign in as `eko501-rep` with that password.
   The realm's browser flow requires a one-time code, so Keycloak first shows its one-time-code
   set-up page. Scan it with an authenticator app (synthetic account; a personal app is fine),
   enter the code, and the SPA opens as the rep. Later logins ask for the password and a code.

6. **When the run is over**, delete the file or put the synthetic values back (step 1 into a new
   file), and stop the composition with `docker compose --env-file .env.eko-dev --profile dev down`.
   Delete the client secret in the Google Cloud project whenever it may have been exposed.

<a id="g-3-the-real-google-consent-run-to-be-run"></a>

## G-3: the real-Google consent run (recorded)

**State: recorded** on 2026-12-06 in
[`google-consent-2026-12-06.md`](google-consent-2026-12-06.md), at the code of verified commit
`49ec25b` (composition built from `f4f9200`). G3-1 settles ADR-0006 *Scope* / A-4: Google granted
exactly `https://www.googleapis.com/auth/calendar.events.owned` for a private Gmail primary
calendar, and the consent screen listed only that permission. The procedure below is kept for a
rerun.

A rerun's record goes to `docs/evidence/EKO-5-01/google-consent-<date>.md` with the
date, the commit SHA (`git rev-parse HEAD`), each command or step below, and what was observed. It
holds no e-mail address, account name, token, code, `state`, client id or client secret. The Gmail
test account is written `<test account>`, and the rep `<synthetic rep>`.

### Preconditions

- The Google Cloud project is in **testing** mode, the `<test account>` Gmail address is one of its
  test users, and the Web OAuth client has the redirect URI
  `https://localhost:8443/google-link/callback`.
- The project's OAuth consent screen lists the scope
  `https://www.googleapis.com/auth/calendar.events.owned`, and no other.
- `.env.eko-dev` is prepared as above, and the composition and Keycloak bootstrap are running from
  it at the commit under test. The frontend's callback page is part of that commit.
- The synthetic account `eko501-rep` (step 5a; the client role `rep` of `eko-backend`) exists and
  has enrolled its one-time code.
- Personal data: synthetic only (DPIA-google-calendar.md). The `<test account>` calendar holds no
  real appointments, and this run reads and writes no event.

The SQL below runs as the PostgreSQL superuser over the container's socket. It selects no
`owner_subject` and no `token` value:

```bash
dc() { docker compose --env-file .env.eko-dev --profile dev "$@"; }
link_row() {
  dc exec -T postgres psql -U postgres -d eko -AtX -c \
    "SELECT state, granted_scope, token IS NOT NULL AS has_token, linked_at, last_used_at, lost_at FROM calendar_link"
}
```

### Step G3-1: consent grants exactly `calendar.events.owned` (ADR-0006 *Scope*, A-4)

1. Log in at `https://localhost:8443/` as `<synthetic rep>` and start the link from the Google
   Calendar screen.
2. On Google's consent screen, signed in as `<test account>`, record the permission text Google
   shows, without the account line. If Google does not offer `calendar.events.owned` for the
   account's primary calendar, or asks for a wider scope, **stop**. Record what was shown. The task
   returns to the human as an ADR-0006 addendum (ADR-0006 *Scope*).
3. Approve. The SPA's callback page completes the link.
4. Run `link_row`. Expected: one row,
   `linked|https://www.googleapis.com/auth/calendar.events.owned|t|<instant>||`.
5. `GET /api/calendar-link` from the signed-in SPA answers `{"status":"linked"}`.

### Step G3-2: relink issues a new refresh token

Before the relink, store a digest of the stored refresh token inside the `backend` container. The
script arrives on standard input and prints only a word:

```bash
digest_step() {
  dc exec -T backend python - "$1" <<'EOF'
import hashlib, pathlib, sys
from sqlalchemy import text
from app.core.crypto import Sealer
from app.core.settings import CalendarSettings, Settings, load_settings
from app.data.database import Database
from app.services.calendar_link import open_credential

engine = Database.from_settings(load_settings(Settings)).engine
sealer = Sealer(load_settings(CalendarSettings).token_key())
with engine.connect() as connection:
    rows = connection.execute(
        text("SELECT owner_subject, token FROM calendar_link WHERE token IS NOT NULL")
    ).all()
assert len(rows) == 1, "expected exactly one stored token"
digest = hashlib.sha256(open_credential(sealer, rows[0][0], bytes(rows[0][1])).encode()).hexdigest()
kept = pathlib.Path("/tmp/eko501-token-digest")
if sys.argv[1] == "before":
    kept.write_text(digest)
    print("stored")
else:
    print("different" if kept.read_text() != digest else "same")
    kept.unlink()
EOF
}
digest_step before      # prints: stored
```

Then relink from the Google Calendar screen (the rep is linked, so the screen offers "relink"),
consent again as `<test account>`, and run:

```bash
digest_step after       # expected: different
link_row                # expected: still one row, state linked, a later linked_at
```

### Step G3-3: unlink revokes the grant at Google

1. Unlink from the Google Calendar screen. `GET /api/calendar-link` answers `not_linked`.
2. `link_row` shows no working link, and `background_job` holds no pending `revoke_link` row once
   the worker has run: `dc exec -T postgres psql -U postgres -d eko -AtX -c "SELECT kind, attempts FROM background_job"`.
3. The `worker` and `backend` logs show the revocation's outcome as a status only:
   `dc logs --since 10m backend worker | grep -i revok`. Record the lines after checking they hold
   no token, code or address.
4. At `https://myaccount.google.com/connections`, signed in as `<test account>`, the project's app
   no longer has access. Record the observation in words, with no screenshot of the account header.

### Step G3-4: a revoked grant reaches the "reconnect" notice (K-04)

1. Link again (as G3-1).
2. Revoke the app's access at `https://myaccount.google.com/connections` as `<test account>`.
   Write down the instant.
3. Within 2 minutes (the worker's check runs every 100 s), `link_row` shows
   `access_lost|...|f|...|...|<instant>`: the token is deleted and the lost instant is set.
4. In the SPA, the reconnect notice appears on every routed page and again after a reload, with no
   value in its text. Relinking clears it.

The 7-day expiry of a testing-mode grant (ADR-0006 *Testing mode*) is not observed in one run. A
revoked grant reaches the same "access lost" path through the same `invalid_grant` answer to a
refresh (ADR-0006 A-6), and this run does not prove the expiry case.

### What the record must state as not proven

- A local run with one `<test account>` proves nothing about a shared environment, another Google
  account type (Workspace) or production.
- Google's answers at other times, rate limits (A-22) and the 7-day expiry are not proven.
- That revocation ends the whole grant (A-23) is shown only for the account and client used.
