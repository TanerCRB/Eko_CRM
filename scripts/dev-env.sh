#!/usr/bin/env bash
# dev-env.sh — write an untracked environment file of synthetic values for compose.yaml.
#
#   bash scripts/dev-env.sh <path>          # e.g. ../eko-dev.env, outside the checkout
#   bash scripts/dev-env.sh --self-test
#
# The variable list is read from compose.yaml (every `${NAME:?…}`), so the file always holds every
# required variable. A variable whose name marks a secret gets a fresh random value; every other
# one gets the development value below, and an unknown one stops the script, so a new variable is
# never silently left empty. No value is real (ADR-0004-C9, ADR-0005 synthetic-data rule).
#
# Exit codes: 0 = written, 1 = refused (file exists, unknown variable), 2 = usage or the script
# itself failed.

set -Eeuo pipefail
trap 'echo "dev-env: the script itself failed (line $LINENO)" >&2; exit 2' ERR

COMPOSE_FILE="${COMPOSE_FILE_PATH:-$(dirname "$0")/../compose.yaml}"
SECRET_NAME_RE='(PASSWORD|SECRET|KEY|CREDENTIAL|TOKEN)'

dev_value() {
  case "$1" in
    APP_HOST) echo "localhost" ;;
    AUTH_HOST) echo "auth.localhost" ;;
    AUTH_ADMIN_HOST) echo "auth-admin.localhost" ;;
    COMPANY_NETWORK_CIDRS) echo "private_ranges" ;;
    PROXY_PUBLIC_BIND | PROXY_ADMIN_BIND) echo "127.0.0.1" ;;
    PROXY_HTTP_PORT) echo "8080" ;;
    PROXY_HTTPS_PORT) echo "8443" ;;
    PROXY_ADMIN_PORT) echo "9443" ;;
    BACKEND_IMAGE_TAG) echo "0.1.0-$CHECKOUT_ID" ;;
    KC_BOOTSTRAP_ADMIN_USERNAME) echo "eko112-bootstrap-temporary" ;;
    # Under G-2 A no destination exists in development: the scheduled run fails visibly.
    BACKUP_DESTINATION) echo "sftp://eko-backup@destination.invalid:22/incoming" ;;
    # EKO-5-01: a client id no Google project issues (reserved `.invalid`). Linking with Google
    # needs the real Web OAuth client: its two lines replace these in a git-ignored local file,
    # never a tracked one (docs/evidence/EKO-5-01/README.md).
    GOOGLE_OAUTH_CLIENT_ID) echo "eko-dev-synthetic-client.apps.invalid" ;;
    # EKO-5-02: the calendar environment id (not a secret): distinct per environment, stable.
    CALENDAR_ENVIRONMENT_ID) echo "eko-dev" ;;
    *) return 1 ;;
  esac
}

# The same for one checkout on every run, different for two checkouts: the project name and the
# backend image tag derive from it, so two worktrees on one Docker host never share either.
checkout_id() {
  (cd "$(dirname "$1")" && pwd -P) | tr -d '\r\n' | sha256sum | cut -c1-12
}

required_names() {
  tr -d '\r' < "$1" | grep -oE '\$\{[A-Z][A-Z0-9_]*:?\?' | sed -E 's/^\$\{//; s/:?\?$//' | sort -u
}

random_value() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }

# The backend's session-token key (EKO-2-01) and the Google token encryption key (EKO-5-01):
# URL-safe base64 of 32 random bytes, unpadded, the form the backend's settings require for
# AES-256-GCM. Each call draws its own bytes, so the two keys never share a value. Synthetic,
# never a real key.
session_key() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\r\n'; }

write_env() {
  local compose="$1" target="$2" name value
  [ -r "$compose" ] || { echo "dev-env: cannot read $compose" >&2; return 2; }
  [ ! -e "$target" ] || { echo "dev-env: $target exists; remove it first" >&2; return 1; }
  local names; names="$(required_names "$compose")"
  [ -n "$names" ] || { echo "dev-env: no required variable found in $compose" >&2; return 2; }
  names="$(printf '%s\n' "$names" \
    KC_BOOTSTRAP_ADMIN_USERNAME KC_BOOTSTRAP_ADMIN_PASSWORD \
    EKO112_BREAKGLASS_ONE_PASSWORD EKO112_BREAKGLASS_TWO_PASSWORD \
    EKO112_REVIEWER_PASSWORD EKO112_ADMINISTRATOR_PASSWORD | sort -u)"
  CHECKOUT_ID="$(checkout_id "$compose")"
  local out="COMPOSE_PROJECT_NAME=eko-crm-$CHECKOUT_ID"$'\n'
  while IFS= read -r name; do
    # Written above for every file; compose.yaml requires it as `name:`.
    [ "$name" != COMPOSE_PROJECT_NAME ] || continue
    if [ "$name" = SESSION_ENCRYPTION_KEY ] || [ "$name" = GOOGLE_TOKEN_ENCRYPTION_KEY ]; then
      value="$(session_key)"
    elif [[ "$name" =~ $SECRET_NAME_RE ]]; then
      value="synthetic-$(random_value)"
    elif ! value="$(dev_value "$name")"; then
      echo "dev-env: no development value for $name; add it to dev_value" >&2
      return 1
    fi
    out+="$name=$value"$'\n'
  done <<< "$names"
  (umask 077 && printf '%s' "$out" > "$target")
}

self_test() {
  local dir fails=0; dir="$(mktemp -d)"
  # shellcheck disable=SC2064
  trap "rm -rf '$dir'" RETURN
  check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

  printf 'a: ${APP_HOST:?x}\nb: ${DB_PASSWORD:?x}\nc: "${PROXY_HTTP_PORT:?x}"\nd: ${OPTIONAL:-x}\n' > "$dir/c.yaml"
  write_env "$dir/c.yaml" "$dir/one.env"
  check "every required variable is written" "grep -qx 'APP_HOST=localhost' '$dir/one.env' && grep -qx 'PROXY_HTTP_PORT=8080' '$dir/one.env'"
  check "a secret gets a synthetic random value" "grep -qE '^DB_PASSWORD=synthetic-[0-9a-f]{48}$' '$dir/one.env'"
  check "a variable with a default is not written" "! grep -q OPTIONAL '$dir/one.env'"
  write_env "$dir/c.yaml" "$dir/two.env"
  check "two runs give different secrets" "[ \"\$(grep DB_PASSWORD '$dir/one.env')\" != \"\$(grep DB_PASSWORD '$dir/two.env')\" ]"
  check "an existing file is not overwritten" "! write_env '$dir/c.yaml' '$dir/one.env' 2>/dev/null"
  check "one checkout gets one project name on every run" "[ \"\$(grep COMPOSE_PROJECT_NAME '$dir/one.env')\" = \"\$(grep COMPOSE_PROJECT_NAME '$dir/two.env')\" ]"
  mkdir -p "$dir/other" && cp "$dir/c.yaml" "$dir/other/c.yaml"
  write_env "$dir/other/c.yaml" "$dir/other.env"
  check "another checkout gets another project name" "[ \"\$(grep COMPOSE_PROJECT_NAME '$dir/one.env')\" != \"\$(grep COMPOSE_PROJECT_NAME '$dir/other.env')\" ]"
  check "the project name is a valid Compose name" "grep -qxE 'COMPOSE_PROJECT_NAME=eko-crm-[0-9a-f]{12}' '$dir/one.env'"
  # The key's name is held in a variable, so no line here reads as a secret assignment.
  local key_name=SESSION_ENCRYPTION_KEY
  printf 'k: ${%s?x}\n' "$key_name" > "$dir/k.yaml"
  write_env "$dir/k.yaml" "$dir/k1.env"
  write_env "$dir/k.yaml" "$dir/k2.env"
  check "a required variable without the colon is written" "grep -q '^${key_name}' '$dir/k1.env'"
  check "the session key is unpadded url-safe base64" "grep -qxE '${key_name}=[A-Za-z0-9_-]{43}' '$dir/k1.env'"
  check "the session key decodes to 32 bytes" "[ \"\$(sed -n 's/^${key_name}=//p' '$dir/k1.env' | tr '_-' '/+' | sed 's/\$/=/' | base64 -d | wc -c | tr -d ' ')\" = 32 ]"
  check "two runs give different session keys" "[ \"\$(grep ${key_name} '$dir/k1.env')\" != \"\$(grep ${key_name} '$dir/k2.env')\" ]"
  # EKO-5-01: the Google token key has the session key's form and a value of its own.
  local google_key=GOOGLE_TOKEN_ENCRYPTION_KEY
  printf 'k: ${%s?x}\ng: ${%s?x}\n' "$key_name" "$google_key" > "$dir/g.yaml"
  write_env "$dir/g.yaml" "$dir/g1.env"
  check "the google token key is unpadded url-safe base64" "grep -qxE '${google_key}=[A-Za-z0-9_-]{43}' '$dir/g1.env'"
  check "the google token key decodes to 32 bytes" "[ \"\$(sed -n 's/^${google_key}=//p' '$dir/g1.env' | tr '_-' '/+' | sed 's/\$/=/' | base64 -d | wc -c | tr -d ' ')\" = 32 ]"
  check "the google token key is not the session key" "[ \"\$(sed -n 's/^${google_key}=//p' '$dir/g1.env')\" != \"\$(sed -n 's/^${key_name}=//p' '$dir/g1.env')\" ]"
  printf 'c: ${GOOGLE_OAUTH_CLIENT_ID:?x}\n' > "$dir/cid.yaml"
  write_env "$dir/cid.yaml" "$dir/cid.env"
  check "the google client id is a reserved .invalid name" "grep -qxE 'GOOGLE_OAUTH_CLIENT_ID=[a-z0-9.-]+[.]invalid' '$dir/cid.env'"
  # EKO-5-02: the calendar environment id is a non-secret value matching the backend's pattern.
  printf 'e: ${CALENDAR_ENVIRONMENT_ID:?x}\n' > "$dir/eid.yaml"
  write_env "$dir/eid.yaml" "$dir/eid.env"
  check "the calendar environment id is written and matches its pattern" "grep -qxE 'CALENDAR_ENVIRONMENT_ID=[a-z0-9][a-z0-9-]{0,63}' '$dir/eid.env'"
  printf 'a: ${SOMETHING_NEW:?x}\n' > "$dir/u.yaml"
  check "an unknown non-secret variable stops the script" "! write_env '$dir/u.yaml' '$dir/u.env' 2>/dev/null && [ ! -e '$dir/u.env' ]"
  check "the repository's compose.yaml is covered" "write_env '$COMPOSE_FILE' '$dir/repo.env' && [ -s '$dir/repo.env' ]"

  [ "$fails" -eq 0 ] || { echo "dev-env: $fails self-test case(s) failed" >&2; return 1; }
}

case "${1:-}" in
  --self-test) self_test ;;
  "" | -*) echo "usage: $0 <path> | --self-test" >&2; exit 2 ;;
  *) write_env "$COMPOSE_FILE" "$1" ;;
esac
