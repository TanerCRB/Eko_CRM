# EKO-5-01: the calendar settings in the composition (2026-12-04)

Local runtime evidence from one Windows host with Docker Engine 29.8.2 and Docker Compose v5.6.0.
It covers commit `8ebb3e69f870773df4d9187571b1d77e9a0586c2` plus the uncommitted EKO-5-01
working tree of branch `EKO-5-01-calendar-link`: the backend change and this task's `compose.yaml`
and `scripts/dev-env.sh` change. The run started at 2026-12-04T22:48:03Z.

Every value came from `bash scripts/dev-env.sh <file>`, a fresh file of synthetic values in a
scratch directory outside the repository, deleted after the run. The Google client id is the
reserved name `eko-dev-synthetic-client.apps.invalid`. The client secret and the token key were
drawn from `/dev/urandom`. The record holds names, exit codes and refusal lines only, never a
value. Each "a value shown" column compares the output with the three Google values of that file.

A local run proves nothing about CI, a shared environment or production.

## 1. `docker compose config`: which service names the settings

Command: `docker compose -p <project> --env-file <synthetic file> [--profile dev] config --format json`.
The JSON was read by a filter that prints, for each service, the four settings and the three
environment-file names (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`,
`GOOGLE_TOKEN_ENCRYPTION_KEY`) found as a key or inside a value.

| Service | Development profile | Shared profile |
|---|---|---|
| `backend` | the four settings | the four settings |
| `worker` | the four settings | the four settings |
| `migrate`, `postgres`, `keycloak`, `proxy`, `frontend`, `backup` | none | none |
| `mailcatcher` | none | not in the profile |

## 2. An environment file without one Google name

The same command with the synthetic file minus one line:

| Line removed | Exit | Compose's message | A value shown |
|---|---|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | 1 | `required variable GOOGLE_OAUTH_CLIENT_ID is missing a value: GOOGLE_OAUTH_CLIENT_ID is required` | no |
| `GOOGLE_OAUTH_CLIENT_SECRET` | 1 | `required variable GOOGLE_OAUTH_CLIENT_SECRET is missing a value: GOOGLE_OAUTH_CLIENT_SECRET is required` | no |
| `GOOGLE_TOKEN_ENCRYPTION_KEY` | 1 | `required variable GOOGLE_TOKEN_ENCRYPTION_KEY is missing a value: GOOGLE_TOKEN_ENCRYPTION_KEY is required` | no |

Each message starts with `error while interpolating services.worker.environment.<setting>:`.
The provider name has no environment-file line. It is the release literal `google`.

## 3. `backend` and `worker` start with the four settings

Commands:
- `docker compose -p <project> --env-file <file> up --build --wait --wait-timeout 900 backend worker`
- then `create proxy frontend keycloak backup` and `--profile dev create mailcatcher`, which create those containers but never start them, so their environment can be read.

| Observation | Result |
|---|---|
| `up` exit code | 0 |
| `backend` 10 s later | running, health `healthy`, 0 restarts |
| `worker` 10 s later | running, 0 restarts, logged `"msg":"worker started"`, which it writes only after it has read its calendar settings |
| `APP_CALENDAR_PROVIDER` in each | `google` |

## 4. The containers' environment

`docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' <container>`, reduced to the four
setting names. "Google values" counts the environment entries, under any name, that hold one of
the three Google values.

| Container (state) | Calendar settings | Google values |
|---|---|---|
| `backend` (running) | `APP_CALENDAR_PROVIDER`, `APP_GOOGLE_OAUTH_CLIENT_ID`, `APP_GOOGLE_OAUTH_CLIENT_SECRET`, `APP_GOOGLE_TOKEN_ENCRYPTION_KEY` | 3 |
| `worker` (running) | the same four | 3 |
| `migrate` (exited 0) | none | 0 |
| `postgres` (running) | none | 0 |
| `keycloak`, `proxy`, `frontend`, `backup`, `mailcatcher` (created) | none | 0 |

## 5. One setting removed or emptied: does the process start?

For each case, one more container of the running service's image was started on the project's
network (`docker run -d --network <project>_default --env-file <the running container's
environment, minus that setting or with it empty> <image> <the service's command>`). The database
was therefore reachable, and the only difference was that one setting. The run was observed
until the container exited, or for at most 60 s.

### `worker` (`python -m app.worker`)

| Setting | Removed | Emptied |
|---|---|---|
| `APP_CALENDAR_PROVIDER` | exited 1 after 2 s | exited 1 after 2 s |
| `APP_GOOGLE_OAUTH_CLIENT_ID` | exited 1 after 4 s | exited 1 after 2 s |
| `APP_GOOGLE_OAUTH_CLIENT_SECRET` | exited 1 after 2 s | exited 1 after 2 s |
| `APP_GOOGLE_TOKEN_ENCRYPTION_KEY` | exited 1 after 2 s | exited 1 after 2 s |
| contrast: nothing removed | still running after 60 s, no configuration error | — |

Each refusal wrote exactly
`configuration error: missing, empty or invalid environment variable(s): <setting>`. No value was
shown.

### `backend` (`python -m app.serve`): **it does not stop**

| Setting | Removed | Emptied |
|---|---|---|
| `APP_CALENDAR_PROVIDER` | still running after 60 s, exit code 0 | the same |
| `APP_GOOGLE_OAUTH_CLIENT_ID` | the same | the same |
| `APP_GOOGLE_OAUTH_CLIENT_SECRET` | the same | the same |
| `APP_GOOGLE_TOKEN_ENCRYPTION_KEY` | the same | the same |
| contrast: nothing removed | still running after 60 s, no configuration error | — |

In every case, the backend's output holds
`configuration error: missing, empty or invalid environment variable(s): <setting>`, naming the
setting, and no value was shown. But the process keeps running.

**Reading.** `backend/app/serve.py` loads `WebSettings` and `AuthSettings` before it starts
Uvicorn, as its own comment requires: "Read before uvicorn starts: its supervisor restarts a
worker that dies on a missing secret, so a check inside the workers would never stop the process
(ADR-0004-C10)". It does not load
`CalendarSettings` there. `CalendarSettings` is read only in `create_app`, inside each Uvicorn
worker process, so a missing calendar setting kills the worker process. The supervisor then
restarts it, and the container never exits.

ADR-0006 *Secrets* ("a missing value stops its component") and the K-02 edge of #328 are
therefore **not met for `backend`**. The fix belongs to `backend/app/serve.py`
(`developer-backend`), outside this role's write set. It was not made here. The runtime test
`test_eko501_each_setting_absent_stops_the_service_naming_it_only[backend-*]` stays red until
it is fixed.

## The same claims as tests

- `backend/tests/static/test_eko501_composition_calendar_settings.py`: sections 1 and 2, both
  profiles, the required forms, the backend's own settings validation, and `dev-env.sh`'s values.
- `backend/tests/runtime/test_eko501_calendar_settings_in_the_composition.py`: sections 3, 4 and 5
  on a composition of its own.

## Not proven here

- CI, a shared host or production. Nothing here was run against a real Google client.
- The G-3 consent run, which is still to be run ([README](README.md#g-3-the-real-google-consent-run-to-be-run)).
- That `backend` stops on a missing calendar setting. It does not (section 5).
- A malformed value other than empty, such as a token key of the wrong length, was not run
  in a container. The unit tests of `CalendarSettings` cover it in-process.
