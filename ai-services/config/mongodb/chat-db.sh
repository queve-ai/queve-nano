#!/bin/sh
# The tools of MongoDB on the database of the chat, as its user librechat (docs/design/software-architecture.md, 2.5).
# Mounted in the container of MongoDB as chat-db: the password comes from its environment (CHAT_DB_PASSWORD), never
# from the command line, which anybody on the machine could read.
#   chat-db mongosh [--eval <script>]... [--shell]      mongosh on the database LibreChat
#   chat-db mongodump|mongorestore <options>...         by hand (the backups use their own tools: docs/design/backups.md)
# For example, from the repository: source scripts/_common.sh; compose <env> exec mongodb chat-db mongosh --shell
set -eu
tool="${1:-}"
[ $# -gt 0 ] && shift
case "$tool" in
  mongosh)
    # Only the result of the last --eval is printed: that of the authentication is not.
    exec mongosh --quiet LibreChat --eval "db.auth('librechat', process.env.CHAT_DB_PASSWORD)" "$@" ;;
  mongodump|mongorestore)
    # The database tools take the password from a configuration file (--config), here only while they run.
    config="$(mktemp)"
    trap 'rm -f "$config"' EXIT
    printf 'password: "%s"\n' "$CHAT_DB_PASSWORD" > "$config"
    "$tool" --config "$config" --username librechat --authenticationDatabase LibreChat "$@" ;;
  *)
    echo "usage: chat-db mongosh|mongodump|mongorestore [options...]" >&2
    exit 2 ;;
esac
