#!/usr/bin/env bash
# The tests of the AI services, without Docker, a GPU or queve-nano. Each group runs apart, and its output is in a file.
#   scripts/test.sh                  all of them
#   scripts/test.sh sdk chat …       only these: common, sdk, adapter, browser, postgres, worker, gpu, web, or the name of a service
# `adapter` skips the tests in a browser, which are in `browser`: they need Chromium and Docker. `postgres` needs Docker.
set -uo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
logs="${TEST_LOGS:-$HOME/.cache/queve/services-tests/logs}"
work="$HOME/.cache/queve/services-tests"
mkdir -p "$logs" "$work"
rm -f "$logs"/*.log
cd "$root" || exit 1
# The tests read the texts in Spanish, with the catalogues.
export PYTHONDONTWRITEBYTECODE=1 QUEVE_URL= QUEVE_LANGUAGE=es
sdk=packages/queve-service-sdk
run=(uv run --quiet --no-project --python 3.13 --with-editable "$root/packages/queve-common" --with-editable "$root/$sdk"
     --with "pytest==9.2.0" --with "pytest-xdist==3.9.0" --with "PyYAML==6.0.3" --with "jsonschema==4.26.0")
pytest=(python -m pytest -q -p no:cacheprovider -W ignore::UserWarning)
services=()
for folder in services/*/; do services+=("$(basename "$folder")"); done

start() {  # start <name> <command…>: in the background
  local name=$1
  shift
  { "$@" > "$logs/$name.log" 2>&1 && echo ok > "$logs/$name.state" || echo failed > "$logs/$name.state"; } &
}

alone() {  # a service with the SDK, and nothing else of the platform
  local name=$1 folder="services/$1" needs=("${@:2}")
  for file in "$folder/requirements.txt" "$folder/tests/requirements.txt"; do
    [[ ! -f "$file" ]] || needs+=(--with-requirements "$root/$file")
  done
  mkdir -p "$work/$name"
  env PYTHONPATH="$root/services" DJANGO_SETTINGS_MODULE=queve_service.standalone.settings_test QUEVE_SERVICE="$name" \
    STANDALONE_DB="$work/$name/db.sqlite3" "${run[@]}" --with-requirements "$root/$sdk/requirements.txt" "${needs[@]}" \
    "${pytest[@]}" --rootdir "$folder" --confcutdir "$folder" "$folder/tests" -m "not queve and not registered" -n 4
}

frame() {  # the pages around them, without queve
  rsync -a --delete --exclude node_modules --exclude ui-kit frontend/ "$work/frame/"
  rsync -a --delete frontend/ui-kit/ "$work/frame/ui-kit/"
  cd "$work/frame" && npm ci --no-audit --no-fund --loglevel=error && npm run --silent check && npm test
}

web() {  # the pages of a service
  local name=$1
  local copy="$work/web-$name"
  mkdir -p "$copy"
  rsync -a --delete --exclude node_modules --exclude ui-kit "services/$name/frontend/" "$copy/"
  rsync -a --delete frontend/ui-kit/ "$copy/ui-kit/"
  cd "$copy" && npm ci --no-audit --no-fund --loglevel=error && npx tsc --noEmit -p . && npx vitest run
}

package_sdk() {
  cd "$sdk" && "${run[@]}" --with-requirements requirements.txt --with-requirements requirements-link.txt "${pytest[@]}" tests -n 4
}

package_common() {
  # With a few processors: with many, the libraries of the verifier ask for more memory than it allows itself.
  cd packages/queve-common && taskset -c 0-7 "${run[@]}" --with-requirements "$root/$sdk/requirements.txt" --with "sentry-sdk==2.77.0" \
    --with "boto3==1.44.18" --with "httpx==0.28.1" --with "moto[server]==5.2.6" --with "h2==4.4.1" --with "hpack==4.2.0" \
    --with "hyperframe==6.1.0" --with-requirements requirements-marking.txt --with-requirements requirements-watermark.txt \
    "${pytest[@]}" tests -n 4
}

adapter() {
  cd platform-adapter && "${run[@]}" --with-requirements requirements.txt --with-requirements container/requirements.txt \
    --with-requirements "$root/$sdk/requirements-deployed.txt" --with-requirements "$root/services/media/requirements.txt" \
    --with-requirements "$root/services/chat/requirements.txt" --with-requirements "$root/services/documents/requirements.txt" \
    --with "playwright==1.63.0" "${pytest[@]}" -n 8 --dist loadgroup "$@"
}

postgres() {  # those of the documents again, with the database that they have in a platform: in SQLite, their search is another code
  local image name="documents-tests-$$"
  image=$(grep -oE 'pgvector/pgvector:[^ ]+' platform-adapter/container/compose.yaml | head -1)
  # shellcheck disable=SC2064  # its name, now
  trap "docker rm --force $name > /dev/null 2>&1" EXIT
  docker run --detach --name "$name" --env POSTGRES_PASSWORD=ofthetests --publish 127.0.0.1::5432 --tmpfs /var/lib/postgresql/data \
    "$image" -c fsync=off > /dev/null || return
  for _ in $(seq 60); do
    docker exec "$name" pg_isready --quiet --host 127.0.0.1 --username postgres && break
    sleep 0.5
  done
  docker exec "$name" psql --quiet --username postgres --dbname template1 --command 'CREATE EXTENSION vector' || return
  # The double of the models gives vectors of 8 numbers.
  DOCUMENTS_EMBEDDING_DIMENSIONS=8 STANDALONE_TEST_POSTGRES=$(docker port "$name" 5432 | head -1) alone documents --with-requirements "$root/$sdk/requirements-deployed.txt"
}

browser() {  # the whole way of a person, in Chromium (playwright install chromium-headless-shell), with the pages built
  local built="$work/built" name folder wait=()
  frame_built() {
    rsync -a --delete --exclude node_modules frontend/ "$built/src/container/" && cd "$built/src/container" \
      && npm ci --no-audit --no-fund --loglevel=error && FRONTEND_OUT="$built/container" npx vite build --config vite.container.config.ts --logLevel warn
  }
  page_built() {
    folder="$built/src/$1"
    mkdir -p "$folder"
    rsync -a --delete --exclude node_modules --exclude ui-kit "services/$1/frontend/" "$folder/"
    rsync -a --delete frontend/ui-kit/ "$folder/ui-kit/"
    cd "$folder" && npm ci --no-audit --no-fund --loglevel=error && QUEVE_SERVICE_OUT="$built/$1" npx vite build --logLevel warn
  }
  mkdir -p "$built/src"
  (frame_built) & wait+=($!)
  for name in summary_page hello media documents; do (page_built "$name") & wait+=($!); done
  for name in "${wait[@]}"; do wait "$name" || return; done
  SERVICES_TEST_FRAME="$built/container" SERVICES_TEST_PAGE="$built/summary_page" SERVICES_TEST_HELLO="$built/hello" \
    SERVICES_TEST_MEDIA="$built/media" SERVICES_TEST_DOCUMENTS="$built/documents" adapter tests/test_container_browser.py tests/test_documents.py
}

worker() {  # the executors of the jobs; the real tools of the watermarks are only in their image
  # Its tests import one another, which the mode of the repository (pyproject.toml) does not let them.
  cd worker && "${run[@]}" --with-requirements requirements.txt --with-requirements "$root/packages/queve-common/requirements-marking.txt" \
    --with-requirements "$root/packages/queve-common/requirements-watermark.txt" "${pytest[@]}" tests -n 4 \
    --ignore tests/test_watermark_tools.py --import-mode=prepend
}

gpu() {  # the executors that ask the engines, and the conversion of documents
  local name
  for name in conversion music speech video; do
    (cd "gpu-services/$name" && "${run[@]}" --with-requirements "$root/worker/requirements.txt" --with-requirements tests/requirements.txt \
      "${pytest[@]}" tests) || return
  done
}

asked=("$@")
[[ $# -gt 0 ]] || asked=(common sdk adapter worker gpu web "${services[@]}")
for name in "${asked[@]}"; do
  case $name in
    common | sdk) start "$name" "package_$name" ;;
    adapter | browser | postgres | worker | gpu) start "$name" "$name" ;;
    web) start frame frame
         for service in "${services[@]}"; do
           [[ ! -f "services/$service/frontend/package.json" ]] || start "web-$service" web "$service"
         done ;;
    *) [[ -d "services/$name/tests" ]] || { echo "There are no tests of $name" >&2; exit 2; }
       start "$name" alone "$name" ;;
  esac
done
wait
status=0
for file in "$logs"/*.log; do
  state=$(cat "${file%.log}.state")
  rm "${file%.log}.state"
  [[ "$state" == ok ]] || status=1
  printf '%-20s %-7s %s\n' "$(basename "$file" .log)" "$state" "$(grep -E 'passed|failed|Tests  ' "$file" | tail -1)"
done
echo "The output of each one: $logs"
exit $status
