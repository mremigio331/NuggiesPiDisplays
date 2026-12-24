#!/bin/bash
# Start the Nuggies display emulator: API, website, a display mode and the LED
# panel page, in a Raspberry Pi OS (arm64) container. Ports are published on
# 127.0.0.1 only. Ctrl-C stops everything.
#
#   ./emulator/run.sh               build if needed, start, open the page
#   ./emulator/run.sh --rebuild     rebuild the image first
#   ./emulator/run.sh --suite bookworm   match an older Pi OS (default trixie)
#   ./emulator/run.sh --no-open     do not open the browser
#   ./emulator/run.sh --shell       open a shell in the running emulator
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
SUITE=trixie
REBUILD=0
OPEN=1
NAME=nuggies-emulator

while [[ $# -gt 0 ]]; do
    case "$1" in
        --rebuild) REBUILD=1 ;;
        --suite) SUITE="$2"; shift ;;
        --no-open) OPEN=0 ;;
        --shell) exec docker exec -it "$NAME" bash ;;
        -h|--help) sed -n 2,11p "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

IMAGE="nuggies-emulator:$SUITE"

command -v docker >/dev/null || { echo "Docker is not installed (Docker Desktop or Colima)." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop and try again." >&2; exit 1; }

if docker ps -q --filter "name=^${NAME}$" | grep -q .; then
    echo "The emulator is already running. Stop it with: docker stop $NAME" >&2
    exit 1
fi

# First free host port at or above $1.
free_port() {
    local p=$1
    while lsof -nP -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1; do p=$((p + 1)); done
    echo "$p"
}
WEB_PORT=$(free_port 8080)
API_PORT=$(free_port 8000)
EMU_PORT=$(free_port 8090)
[[ $EMU_PORT == "$WEB_PORT" ]] && EMU_PORT=$(free_port $((WEB_PORT + 1)))

if [[ $REBUILD == 1 ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "Building $IMAGE (Raspberry Pi OS $SUITE, arm64). The first build takes a few minutes."
    # Only the files the image needs go in the build context. macOS extended
    # attributes are left out: the Docker daemon refuses them.
    (cd "$REPO" && COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -cf - requirements-api.txt requirements-display.txt \
        website/package.json website/package-lock.json emulator/docker) |
        docker build --platform linux/arm64 --build-arg PIOS_SUITE="$SUITE" \
            -t "$IMAGE" -f emulator/docker/Dockerfile -
fi

TZ_NAME=$(readlink /etc/localtime 2>/dev/null | sed 's#.*/zoneinfo/##')

docker run -d --rm --init --name "$NAME" \
    -p "127.0.0.1:$API_PORT:8000" \
    -p "127.0.0.1:$WEB_PORT:8080" \
    -p "127.0.0.1:$EMU_PORT:8090" \
    -v "$REPO:/app" \
    -v "$REPO/emulator/docker/setup.sh:/app/setup.sh:ro" \
    -v "nuggies-emu-node-modules-$SUITE:/app/website/node_modules" \
    -e NUGGIES_EMU_TZ="${TZ_NAME:-UTC}" \
    -e NUGGIES_EMU_WEBSITE_URL="http://127.0.0.1:$WEB_PORT" \
    -e NUGGIES_EMU_API_URL="http://127.0.0.1:$API_PORT" \
    "$IMAGE" >/dev/null

trap 'echo; echo "Stopping emulator..."; docker stop "$NAME" >/dev/null 2>&1 || true' INT TERM

printf "Starting"
for _ in $(seq 1 120); do
    if curl -fs "http://127.0.0.1:$EMU_PORT/" >/dev/null 2>&1 &&
        curl -fs "http://127.0.0.1:$API_PORT/api/system/status" >/dev/null 2>&1; then
        break
    fi
    docker ps -q --filter "name=^${NAME}$" | grep -q . || { echo; docker logs "$NAME" 2>&1 | tail -30; exit 1; }
    printf "."
    sleep 1
done
echo

cat <<EOF

  Emulator  http://127.0.0.1:$EMU_PORT
  Website   http://127.0.0.1:$WEB_PORT   (first start compiles for ~30s)
  API       http://127.0.0.1:$API_PORT/api
  Logs      docker exec $NAME tail -f /var/log/nuggies/display.log
  Shell     ./emulator/run.sh --shell

  Ctrl-C to stop.
EOF

[[ $OPEN == 1 ]] && command -v open >/dev/null && open "http://127.0.0.1:$EMU_PORT"

docker logs -f "$NAME" &
wait $! || true
