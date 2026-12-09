# EKO-5-02: calendar environment id in the composition (2026-12-08)

Local runtime evidence from one Windows host, Docker Engine 29.8.2 and Docker Compose v5.6.0.
It covers base commit `d05a44a103d910fe8d96c67d08bc267d41a9319e` plus the uncommitted EKO-5-02
working tree (branch `EKO-5-02-google-mirror`): the task's `compose.yaml` and `scripts/dev-env.sh`
change together with the backend change in the same tree. Run finished 2026-12-08T11:01Z.
Every value came from `bash scripts/dev-env.sh <file>` into a scratch directory outside the
repository, deleted after the run. The environment id is the synthetic, non-secret `eko-dev`.
Local proof; it says nothing about CI, a shared environment or production.

## 1. `docker compose config`

Command: `docker compose -p <project> --env-file <synthetic file> [--profile dev] config --format json`.

| Environment file | Profile | Exit | Observed |
|---|---|---|---|
| `CALENDAR_ENVIRONMENT_ID` line removed | development | 1 | `error while interpolating services.backend.environment.APP_CALENDAR_ENVIRONMENT_ID: required variable CALENDAR_ENVIRONMENT_ID is missing a value: CALENDAR_ENVIRONMENT_ID is required` (and the same for `services.worker`) |
| `CALENDAR_ENVIRONMENT_ID` line removed | shared (none) | 1 | the same two messages |
| complete file | development | 0 | `APP_CALENDAR_ENVIRONMENT_ID` is `eko-dev` |
| complete file | shared (none) | 0 | `APP_CALENDAR_ENVIRONMENT_ID` is `eko-dev` |

The rendered JSON shows the setting twice: once in `backend`, once in `worker`, same value.

## 2. `backend` and `worker` start with the value

Command: `docker compose -p eko-evid-5502 --env-file <file> up --build --wait --wait-timeout 500 backend worker`.

| Observation | Result |
|---|---|
| `up` exit code | 0 (about 65 s including the image build) |
| `backend` 10 s after | running, health `healthy`, 0 restarts |
| `worker` 10 s after | running, 0 restarts, logged `worker started` once |
| `APP_CALENDAR_ENVIRONMENT_ID` in each container (`docker inspect`) | `eko-dev` |
| `configuration error` lines in the backend log | 0 |

The throwaway project was brought down with `docker compose down` afterwards (no `-v`: no
existing volume was deleted; the project's own named volumes remain).

## 3. `dev-env.sh`

`bash scripts/dev-env.sh --self-test` has a new case: the value is written and matches
`CALENDAR_ENVIRONMENT_ID=[a-z0-9][a-z0-9-]{0,63}`. With the `dev_value` line removed, the script
stops (`no development value for CALENDAR_ENVIRONMENT_ID`) and the case does not pass; with it
present all cases pass.

## Not proven here

- CI, a shared host or production; no production environment id is chosen or checked.
- That a changed id leaves old events unrecognised: that is a backend behaviour, not run here.
- The id's pattern is validated by the backend's settings; a malformed value in a container
  was not run here.
- Nothing ran against a real Google client.
