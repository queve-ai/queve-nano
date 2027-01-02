#!/usr/bin/env bash
# An AI service, developed and tested alone: with the SDK, a project and a person of its own, SQLite and simulated models. It needs
# neither the platform, nor a GPU, nor Docker.
#   scripts/service-dev.sh new <name>                 a new service in services/<name>, from the template (services/hello)
#   scripts/service-dev.sh run <folder> [port]        it, with its page, in http://127.0.0.1:8010
#   scripts/service-dev.sh watch <folder> [port]      the same, and its page is built again after every change
#   scripts/service-dev.sh test <folder> [arguments]  its tests: first those of its page, then those of Python (with the arguments)
#   scripts/service-dev.sh migrations <folder>        its migrations (makemigrations)
#   scripts/service-dev.sh build <folder>             its page, built
#   scripts/service-dev.sh lock <folder>              the package-lock.json of its page, after a change of its package.json
#
# Its data and the builds are in ~/.cache/queve/service-dev/, never in the repository. A page needs node and npm.
# With real models: QUEVE_URL is not here; run it in the container (docs/development/ai-services/tutorial/4-your-own-service.md).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
info() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
require() { local tool; for tool in "$@"; do command -v "$tool" >/dev/null || die "$tool is missing"; done; }
unset PYTHONDONTWRITEBYTECODE
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-$HOME/.cache/queve/pycache}"
CACHE="$HOME/.cache/queve/service-dev"
TREE_ID="$(basename "$ROOT")-$(printf '%s' "$ROOT" | sha256sum | cut -c1-8)"
TEMPLATE="$ROOT/services/hello"
SDK="$ROOT/packages/queve-service-sdk"

usage() { sed -n '2,/^set -euo/p' "$0" | grep '^#' | sed 's/^# \{0,1\}//'; exit 2; }

# The folder of a service and its name (that of its folder, which is its app): it has its manifest.
service_folder() {
  local dir
  [[ -n "${1:-}" ]] || usage
  dir="$(cd "$1" 2>/dev/null && pwd)" || die "no folder $1"
  [[ -f "$dir/queve-service.toml" ]] || die "$dir has no queve-service.toml: it is not a service"
  [[ "$(basename "$dir")" =~ ^[a-z][a-z0-9_]*$ ]] || die "the name of the folder is that of its app: lowercase, digits and _"
  echo "$dir"
}

# alone <folder> <settings> <command...>: a command of the service alone, from the folder that holds it (the app is its folder).
alone() {
  local dir="$1" settings="$2" name requirements=() file; shift 2
  name="$(basename "$dir")"
  for file in "$dir/requirements.txt" "$dir/tests/requirements.txt"; do
    [[ ! -f "$file" ]] || requirements+=(--with-requirements "$file")
  done
  mkdir -p "$CACHE/$name"
  (cd "$(dirname "$dir")" && env PYTHONPATH="$(dirname "$dir")" DJANGO_SETTINGS_MODULE="$settings" QUEVE_SERVICE="$name" \
     STANDALONE_DB="${SERVICE_DB:-$CACHE/$name/db.sqlite3}" uv run --quiet --no-project --python 3.13 \
     --with-requirements "$SDK/requirements.txt" "${requirements[@]}" --with-editable "$ROOT/packages/queve-common" \
     --with-editable "$SDK" "$@")
}

migrate_all='
import django
django.setup()
from django.conf import settings
from django.core.management import call_command
for alias in settings.DATABASES:
    call_command("migrate", database=alias, verbosity=0)
'

# The page of a service with a build of its own (frontend/ of its folder): its copy, its build and its tests, in
# $CACHE/$TREE_ID/<name>/ (one per tree, as the build of the shell: two trees build at once), each command under its
# lock (quick and integration may build it at once).
export npm_config_cache="${FRONTEND_NPM_CACHE:-$HOME/.cache/queve/frontend/npm}" npm_config_update_notifier=false \
  npm_config_fund=false
page_home() { echo "$CACHE/$TREE_ID/$(basename "$1")"; }
has_page_build() { [[ -f "$1/frontend/package.json" ]]; }

# page_sync <folder>: its frontend/ in the copy, with @queve/ui-kit of this tree as its workspace ui-kit/.
page_sync() {
  local work
  work="$(page_home "$1")/frontend"
  mkdir -p "$work"
  rsync -a --delete --exclude node_modules --exclude dist --exclude /ui-kit "$1/frontend/" "$work/"
  rsync -a --delete --exclude node_modules "$ROOT/frontend/ui-kit/" "$work/ui-kit/"
}

# page_modules <folder>: its node_modules up to date with its lock (npm ci only when the lock or @queve/ui-kit changed).
page_modules() {
  local work sha
  require node npm rsync
  [[ -f "$1/frontend/package-lock.json" ]] || die "$1/frontend has no package-lock.json: scripts/service-dev.sh lock $1"
  page_sync "$1"
  work="$(page_home "$1")/frontend"
  sha="$(cat "$work/package-lock.json" "$work/ui-kit/package.json" | sha256sum | cut -d' ' -f1)"
  if [[ ! -f "$work/node_modules/.lock-sha" || "$(cat "$work/node_modules/.lock-sha")" != "$sha" ]]; then
    info "npm ci of the page of $(basename "$1") (in $work)" >&2
    (cd "$work" && npm ci --no-audit --loglevel=error >&2)
    echo "$sha" > "$work/node_modules/.lock-sha"
  fi
}

# page_locked <folder> <command...>: the command under the lock of the copy of its page.
page_locked() {
  local home
  home="$(page_home "$1")"; shift
  mkdir -p "$home"
  (flock 9; "$@") 9>"$home/.lock"
}

# page_build <folder>: its build in <home>/static/<name>/ (QUEVE_SERVICE_OUT of its vite.config.ts). Prints the folder
# of its static files (STANDALONE_STATIC).
page_build_unlocked() {
  local home name
  home="$(page_home "$1")"; name="$(basename "$1")"
  page_modules "$1"
  (cd "$home/frontend" && QUEVE_SERVICE_OUT="$home/static/$name" npx vite build --logLevel warn >&2)
  [[ -d "$home/static/$name" ]] || die "the build of the page of $name left nothing in $home/static/$name"
}
page_build() {
  page_locked "$1" page_build_unlocked "$1"
  echo "$(page_home "$1")/static"
}

# page_test <folder>: the type check of its page and its tests of Vitest.
page_test_unlocked() {
  page_modules "$1"
  (cd "$(page_home "$1")/frontend" && { [[ ! -f tsconfig.json ]] || npx tsc --noEmit -p .; } && npx vitest run)
}

command="${1:-}"; shift || true
case "$command" in
  new)
    name="${1:-}"
    [[ "$name" =~ ^[a-z][a-z0-9_]*$ ]] || die "the name of a service: lowercase, digits and _ (that of its app)"
    [[ ! -e "$ROOT/services/$name" ]] || die "$name exists"
    require rsync
    rsync -a --exclude __pycache__ --exclude node_modules --exclude /shots/ "$TEMPLATE/" "$ROOT/services/$name/"     # its screenshots, its own
    [[ ! -d "$ROOT/services/$name/static/hello" ]] || mv "$ROOT/services/$name/static/hello" "$ROOT/services/$name/static/$name"
    class="$(python3 -c 'import sys; print("".join(p.capitalize() for p in sys.argv[1].split("_")))' "$name")"
    # Its addresses and its element with - where the name has _ (a [[page]] path is words with -).
    dashed="${name//_/-}"
    grep -rlZ --exclude-dir=__pycache__ -e hello -e Hello "$ROOT/services/$name" \
      | xargs -0 sed -i -e "s/HelloConfig/${class}Config/g" -e "s/HelloPage/${class}Page/g" -e "s|static/hello/|static/$name/|g" \
          -e "s|/internal/hello/|/internal/$name/|g" -e "s|/hello/|/$dashed/|g" -e "s|path = \"hello/\"|path = \"$dashed/\"|" -e "s/queve-hello/queve-$dashed/g" \
          -e "s/hello/$name/g"
    # Its title, from its name (my_notes: «My notes»), where the template says «Greetings», in its two languages. What it does is
    # still that of the template (a model greets) until its code changes.
    title="$(python3 -c 'import sys; print(sys.argv[1].replace("_", " ").capitalize())' "$name")"
    grep -rlZ --exclude-dir=__pycache__ --exclude-dir=node_modules -e Greetings -e Saludos "$ROOT/services/$name" \
      | xargs -0 -r sed -i -E -e "s/([\"«])(Greetings|Saludos)([\"»])/\1$title\3/g"
    # Its page (frontend/, React with a build of its own): its component and its tests with its name.
    [[ ! -f "$ROOT/services/$name/frontend/src/HelloPage.tsx" ]] \
      || mv "$ROOT/services/$name/frontend/src/HelloPage.tsx" "$ROOT/services/$name/frontend/src/${class}Page.tsx"
    [[ ! -f "$ROOT/services/$name/frontend/src/hello.test.tsx" ]] \
      || mv "$ROOT/services/$name/frontend/src/hello.test.tsx" "$ROOT/services/$name/frontend/src/$name.test.tsx"
    info "services/$name («$title»), from the template, and its tests pass as it is. Change its manifest (queve-service.toml), its code"
    echo "    (service.py: it greets), its page (frontend/src/) and its texts (locale/es.json). Then:"
    echo "    scripts/service-dev.sh test services/$name"
    echo "    scripts/service-dev.sh run services/$name"
    ;;
  run|watch)
    dir="$(service_folder "${1:-}")"; port="${2:-8010}"
    require uv
    name="$(basename "$dir")"
    if has_page_build "$dir"; then
      STANDALONE_STATIC="$(page_build "$dir")"
      export STANDALONE_STATIC
      if [[ "$command" == watch ]]; then
        home="$(page_home "$dir")"
        ( while sleep 1; do page_sync "$dir"; done ) &
        syncer=$!
        (cd "$home/frontend" && QUEVE_SERVICE_OUT="$home/static/$name" QUEVE_SERVICE_SOURCEMAPS=inline \
           exec npx vite build --watch --mode development --logLevel warn) &
        builder=$!
        trap 'kill "$syncer" "$builder" 2>/dev/null || true' EXIT
      fi
    elif [[ "$command" == watch ]]; then
      die "$name has no page to build (frontend/): scripts/service-dev.sh run $dir"
    fi
    info "$name alone, with its data in $CACHE/$name"
    alone "$dir" queve_service.standalone.settings python -c "$migrate_all"
    echo "    http://127.0.0.1:$port/p/0000000001/$name/   (API: Authorization: Bearer ${STANDALONE_TOKEN:-standalone}, as its page, or ${STANDALONE_KEY:-sk-standalone}, as a program)"
    alone "$dir" queve_service.standalone.settings python -m django runserver "127.0.0.1:$port"
    ;;
  build)
    dir="$(service_folder "${1:-}")"
    has_page_build "$dir" || die "$dir has no frontend/package.json: its page is a module of its static files, without a build"
    static="$(page_build "$dir")"
    info "The page of $(basename "$dir"), built in $static/$(basename "$dir")"
    ;;
  lock)
    dir="$(service_folder "${1:-}")"
    has_page_build "$dir" || die "$dir has no frontend/package.json"
    require node npm rsync
    lock_page() {
      local work
      work="$(page_home "$1")/frontend"
      page_sync "$1"
      (cd "$work" && npm install --no-audit --loglevel=error)
      cp "$work/package-lock.json" "$1/frontend/package-lock.json"
      cat "$work/package-lock.json" "$work/ui-kit/package.json" | sha256sum | cut -d' ' -f1 > "$work/node_modules/.lock-sha"
    }
    page_locked "$dir" lock_page "$dir"
    info "$dir/frontend/package-lock.json updated"
    ;;
  migrations)
    dir="$(service_folder "${1:-}")"
    require uv
    alone "$dir" queve_service.standalone.settings python -m django makemigrations "$(basename "$dir")"
    ;;
  test)
    dir="$(service_folder "${1:-}")"; shift
    status=0
    if has_page_build "$dir"; then
      info "The page of $(basename "$dir")"
      # The texts in Spanish, with the catalogue: what the tests read.
      page_locked "$dir" page_test_unlocked "$dir" || status=$?
      STANDALONE_STATIC="$(page_build "$dir")" || status=$?
      export STANDALONE_STATIC
    fi
    info "$(basename "$dir") alone"
    QUEVE_LANGUAGE=es alone "$dir" queve_service.standalone.settings_test python -m pytest -q -p no:cacheprovider --rootdir "$dir" \
      --confcutdir "$dir" -W ignore::UserWarning "$dir/tests" -m "not queve and not registered" "$@" || status=$?
    python3 "$ROOT/scripts/check_texts.py" "$dir" || status=$?
    exit $status
    ;;
  *) usage ;;
esac
