#!/usr/bin/env bash
# The client of the container in Keycloak (keycloak-client.json: only the sign-in), when queve-nano has not registered it:
# made or made again with the tool of the container of Keycloak (docs/design/platform-adapter.md, 6). The same file is also that
# of keycloak-config-cli, whose format it has.
#   KC_CLI_PASSWORD=<of the administrator> platform-adapter/container/keycloak-client.sh <env file> <container of Keycloak> [address of Keycloak in it]
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
settings="${1:?the env file (env.example)}" container="${2:?the container of Keycloak}" server="${3:-http://localhost:8080/auth}"
: "${KC_CLI_PASSWORD:?the password of the administrator of Keycloak}"
export KC_CLI_PASSWORD

setting() { sed -n "s/^$1=//p" "$settings" | tail -1; }
url="$(setting SERVICES_URL)" secret="$(setting ADAPTER_KEYCLOAK_SECRET)" realm="$(setting ADAPTER_KEYCLOAK_REALM)"
[[ -n "$url" && ${#secret} -ge 32 ]] || { echo "SERVICES_URL, and an ADAPTER_KEYCLOAK_SECRET of 32 characters or more, in $settings" >&2; exit 1; }

# By its input, so that no secret is in the arguments of a process.
sed -e "s|\$(env:SERVICES_URL)|$url|" -e "s|\$(env:SERVICES_CLIENT_SECRET)|$secret|" -e "s|\"realm\": \"nano\"|\"realm\": \"$realm\"|" \
    "$here/keycloak-client.json" |
  docker exec -i -e KC_CLI_PASSWORD "$container" bash -euo pipefail -c '
    kc() { /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/services-kcadm; }
    trap "rm -f /tmp/services-kcadm" EXIT
    kc config credentials --server "$1" --realm master --user "${KC_BOOTSTRAP_ADMIN_USERNAME:-admin}"
    kc create partialImport -r "$2" -s ifResourceExists=OVERWRITE -f - >/dev/null' - "$server" "$realm"
echo "The client «services» of the realm $realm, for $url"
