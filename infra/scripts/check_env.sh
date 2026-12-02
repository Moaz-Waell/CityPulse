#!/usr/bin/env bash
# CityPulse H-04 environment check (macOS / Linux / Git Bash on Windows)
# Usage: bash infra/scripts/check_env.sh > check_env_<yourname>.txt 2>&1
# Paste the whole output file in the team chat / to the architect.

line() { printf '\n==== %s ====\n' "$1"; }
run()  { printf '$ %s\n' "$*"; "$@" 2>&1 | head -n "${LIMIT:-15}" || echo "!! FAILED: $*"; }
have() { command -v "$1" >/dev/null 2>&1; }

line "Machine"
uname -a 2>/dev/null || ver
if have sysctl && sysctl -n hw.memsize >/dev/null 2>&1; then
  echo "RAM_GB=$(( $(sysctl -n hw.memsize) / 1024 / 1024 / 1024 ))"
elif [ -r /proc/meminfo ]; then
  awk '/MemTotal/ {printf "RAM_GB=%.0f\n", $2/1024/1024}' /proc/meminfo
fi

line "Git identity (must match a VERIFIED email on your GitHub account)"
run git --version
echo "user.name  = $(git config --global user.name)"
echo "user.email = $(git config --global user.email)"
echo "core.autocrlf = $(git config --global core.autocrlf)"
have gh && run gh auth status || echo "gh CLI not installed (optional but recommended)"

line "Docker"
run docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}'
run docker compose version
LIMIT=3 run docker info --format 'CPUs={{.NCPU}} MemBytes={{.MemTotal}}'
LIMIT=5 run docker run --rm hello-world
LIMIT=2 run docker run --rm postgis/postgis:18-3.6 postgres --version
LIMIT=2 run docker run --rm redis:8.10 redis-server --version

line "Python tooling"
run uv --version
LIMIT=20 run uv python list --only-installed

line "Node"
run node --version
run npm --version

line "Flutter / Dart / Android"
run flutter --version
run dart --version
LIMIT=60 run flutter doctor -v
run flutter emulators
run adb devices
run flutter devices

if [ "$(uname)" = "Darwin" ]; then
  line "iOS (Mac only — optional)"
  run xcodebuild -version
  run xcrun simctl list devices available
fi

line "Editors / agents (optional)"
have claude  && run claude --version  || echo "claude CLI: not found"
have cursor  && run cursor --version  || echo "cursor CLI: not found (fine if you use the app)"
have code    && run code --version    || echo "VS Code CLI: not found"

line "Done"
date
