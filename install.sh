#!/bin/sh
# Install the latest version of queve-nano, in the directory queve-nano of the current one:
#
#   curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | sh
#
# It downloads the script of that version, or of the one in QUEVE_NANO_VERSION, and runs its "install"
# with the same options.
set -eu

main() {
  if [ "$(uname -s)" != Linux ]; then
    echo "queve-nano: it only works on Linux." >&2
    exit 1
  fi
  if [ -e queve-nano/compose.yaml ]; then
    echo "queve-nano: it is already installed in $PWD/queve-nano. To upgrade: ./queve-nano upgrade" >&2
    exit 1
  fi
  mkdir -p queve-nano
  cd queve-nano
  case ${QUEVE_NANO_VERSION:-} in
    [0-9]*) release=download/v$QUEVE_NANO_VERSION ;;
    *) release=latest/download ;;
  esac
  curl -fsSLO "https://github.com/queve-ai/queve-nano/releases/$release/queve-nano"
  chmod +x queve-nano
  # The input is this script, so the questions are answered in the terminal, if there is one.
  terminal=/dev/null
  if (: < /dev/tty) 2> /dev/null; then terminal=/dev/tty; fi
  ./queve-nano install "$@" < "$terminal"
  echo "It is in $PWD. See what you can do there with ./queve-nano help"
}

# At the end, so that nothing runs if the download is cut.
main "$@"
