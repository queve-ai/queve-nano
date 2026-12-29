#!/bin/sh
# Say if this computer has what it needs to lend its GPU to a queve-nano platform, and how to get
# what is missing. It only looks: it does not install nor change anything.
#
#   curl -fsSLO https://raw.githubusercontent.com/queve-ai/queve-nano/main/check-gpu.sh
#   sh check-gpu.sh https://ai.example.org
set -u

# With glibc, that the tool of NVIDIA needs.
IMAGE=debian:stable-slim
TOOLKIT=https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
missing=0 notes=0

good() { echo "✅ $1"; }
note() { notes=$((notes + 1)) && echo "⚠️  $1" && echo "   $2"; }
bad() { missing=$((missing + 1)) && echo "❌ $1" && echo "   $2"; }
has() { command -v "$1" > /dev/null 2>&1; }

# Whether a version, such as 2.23.1, is that one or later.
since() { [ "$(printf '%s\n' "$1" "$2" | sort -V | head -n 1)" = "$2" ]; }

system() {
  if [ "$(uname -s)" != Linux ]; then
    bad "This is not Linux" "The platform only uses computers with Linux."
    return
  fi
  case $(uname -m) in
    x86_64 | aarch64) good "Linux, $(uname -m)" ;;
    *) bad "The processor is $(uname -m)" "The images are only for x86_64 and aarch64." ;;
  esac
}

docker_answers() {
  code=$(curl --insecure --silent --max-time 5 --output /dev/null --write-out '%{http_code}' https://127.0.0.1:2376/version 2> /dev/null)
  [ "${code:-000}" != 000 ]
}

docker_ready() {
  if ! has docker; then
    bad "Docker is not installed" "Install it: https://docs.docker.com/engine/install/"
    return 1
  fi
  if ! problem=$(docker info 2>&1 > /dev/null); then
    case $problem in
      *"permission denied"*)
        bad "Your user cannot use Docker" "Run: sudo usermod -aG docker $(id -un), and sign in again. Who uses Docker can do anything on the computer." ;;
      *) bad "Docker is installed, but it does not answer" "Start it: sudo systemctl start docker" ;;
    esac
    return 1
  fi
  good "Docker works"
  version=$(docker compose version --short 2> /dev/null | sed 's/^v//')
  if [ -n "$version" ] && since "$version" 2.23.1; then
    good "Docker Compose $version"
  else
    note "Docker Compose is ${version:-missing}, and not 2.23.1 or later" \
      "You only need it to leave the computer to the platform: https://docs.docker.com/compose/install/linux/"
  fi
  ports=$(has ss && ss -ltn 2> /dev/null)
  # The second one usually asks for a certificate, and then nobody enters without it.
  if echo "$ports" | grep -qE ':2375\b' || { echo "$ports" | grep -qE ':2376\b' && docker_answers; }; then
    bad "Docker listens on the network, and does not ask for a certificate" \
      "Close its port, 2375 or 2376, before leaving the computer to the platform: through it, the filter that protects you is useless."
  elif echo "$ports" | grep -qE ':2376\b'; then
    note "Docker listens on the network, in the port 2376" "It asks for a certificate, which is right. Close it if you do not use it."
  fi
}

gpu() {
  if ! has nvidia-smi; then
    bad "There is no NVIDIA GPU, or its driver is not installed" \
      "Install the driver of your distribution. Without a GPU, ask the administrator: only small models are possible."
    return 1
  fi
  if ! cards=$(nvidia-smi --query-gpu=name,memory.total,driver_version,compute_cap --format=csv,noheader 2>&1); then
    bad "The driver of NVIDIA does not work" "It says: $(echo "$cards" | head -n 1). After installing or updating it, restart the computer."
    return 1
  fi
  # Some computers have the same memory for everything.
  memory=$(awk '/^MemTotal/ { print int($2 / 1024) }' /proc/meminfo)
  echo "$cards" | sed "s|\\[N/A\\]|$memory MiB, shared with the computer|" | while read -r card; do good "GPU: $card"; done
  if echo "$cards" | awk -F ', ' '$4 + 0 < 7.5 { old = 1 } END { exit !old }'; then
    note "It has an old GPU" "It is useful, but some engines need a special image. Tell the administrator which GPU it is."
  fi
  if [ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2> /dev/null)" ]; then
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader 2> /dev/null | grep -v N/A | paste -sd ',' - | sed 's/,/, /g')
    note "Some programs are using the GPU now${used:+: $used}" "A model takes almost all its memory. nvidia-smi says which ones they are."
  fi
}

gpu_in_docker() {
  echo "   Trying the GPU in a container. The first time, it downloads a small image..."
  if problem=$(docker run --rm --gpus all "$IMAGE" nvidia-smi --list-gpus 2>&1); then
    good "The containers see the GPU"
    return
  fi
  case $problem in
    *"could not select device driver"* | *"unknown or invalid runtime"*)
      bad "The containers do not see the GPU: the NVIDIA Container Toolkit is missing" \
        "Install it, and do its step 'Configuring Docker': $TOOLKIT" ;;
    *) bad "The containers do not see the GPU" "Docker says: $(echo "$problem" | tail -n 1)" ;;
  esac
}

disk() {
  place=$(docker info --format '{{.DockerRootDir}}' 2> /dev/null)
  free=$(df -Pk "$place" 2> /dev/null | awk 'NR == 2 { print int($4 / 1000000) }')
  [ -n "$free" ] || return
  if [ "$free" -ge 100 ]; then
    good "$free GB free where Docker keeps its data"
  else
    note "Only $free GB free where Docker keeps its data, $place" \
      "An engine takes from 10 to 50 GB, and a model from 1 to some tens."
  fi
}

platform() {
  if ! has curl; then
    note "curl is missing, so the connection has not been tried" "Install it with the packages of your distribution."
    return
  fi
  # As the container that connects it does. The certificate does not matter: it checks another key.
  answer=$(curl --insecure --silent --http1.1 --max-time 5 --output /dev/null --write-out '%{http_code}' \
    --header 'Connection: Upgrade' --header 'Upgrade: websocket' --header 'Sec-WebSocket-Version: 13' \
    --header "Sec-WebSocket-Key: $(head -c 16 /dev/urandom | base64)" --header 'Sec-WebSocket-Protocol: chisel-v3' "$1/nodes")
  case $answer in
    101) good "It reaches the platform, $1" ;;
    000) bad "It does not reach $1" "Check the address, and that this computer can open it in a browser." ;;
    *) bad "It reaches $1, but it cannot keep a connection open" \
      "It is not the address of a platform, or something in the middle, such as a proxy, does not allow WebSocket. Tell the administrator that it answers $answer." ;;
  esac
}

main() {
  address=${1:-}
  address=${address%/}
  case $address in
    "" | https://*) ;;
    *) echo "Write the address of the platform with https://, such as https://ai.example.org" >&2 && exit 2 ;;
  esac
  system
  if docker_ready; then
    if gpu; then gpu_in_docker; fi
    disk
  else
    gpu
  fi
  if [ -n "$address" ]; then
    platform "$address"
  else
    note "The connection has not been tried" "Repeat it with the address of the platform: sh check-gpu.sh https://ai.example.org"
  fi
  echo
  if [ "$missing" -gt 0 ]; then
    echo "Not yet: solve what has a ❌, and run this again."
    exit 1
  fi
  if [ "$notes" -gt 0 ]; then echo "This computer can be lent. Read what has a ⚠️ before."; else echo "This computer can be lent."; fi
  echo "Send the lines above to the administrator, who tells you the next step."
}

# At the end, so that nothing runs if the download is cut.
main "$@"
