#!/usr/bin/env bash
# Deploy a pinned release of main: IVIK V0, its MCP adapter and IVIK Alpha.
#
#   scripts/deploy.sh            newest commit on origin/main
#   scripts/deploy.sh COMMIT     that commit; also how to roll back
#   NO_SNAPSHOT=1                go on without V0's snapshot, when V0 is too broken to make one
#
# Builds from the commit itself, never from this checkout's files, into
# ~/.local/lib/ivik/release-<commit>/. Then it takes a V0 snapshot, points
# `current` at the release, installs the units in deploy/ and restarts what was
# running. If a service isn't ready in time, everything goes back as it was.
# Code only: stored data is never rolled back.
set -euo pipefail
shopt -s nullglob
die() { echo "deploy: $*" >&2; exit 1; }
cd "$(dirname "${BASH_SOURCE[0]}")/.."
lib="$HOME/.local/lib/ivik"
bin="$HOME/.local/bin"
units="$HOME/.config/systemd/user"
services=(ivik-v0.service ivik-alpha.service)
timers=(ivik-v0-backup.timer ivik-v0-metrics.timer)
python=3.12.16 # for Alpha; deploy/alpha-requirements.lock was made for 3.12
command -v uv >/dev/null || die "uv not found"

mkdir -p "$lib" "$bin" "$units"
exec 9>"$lib/.lock"
flock -n 9 || die "another deployment is running"
git fetch --quiet origin main
sha="$(git rev-parse --verify --quiet --end-of-options "${1:-origin/main}^{commit}")" || die "no such commit: ${1:-origin/main}"
git merge-base --is-ancestor "$sha" origin/main || die "$sha is not on origin/main"
git cat-file -e "$sha:scripts/deploy.sh" 2>/dev/null || die "$sha is older than this script"
release="$lib/release-${sha:0:12}"
tmp="" saved="" switched=""

cleanup() {
  [[ -z "$switched" ]] || go_back
  rm -rf "$tmp" "$saved"
}
trap cleanup EXIT

build() {
  tmp="$(mktemp -d "$lib/.new-XXXXXX")"
  git archive "$sha" ivik.py ivik ivik_alpha samples/experiment-006.7 deploy | tar -x -C "$tmp"
  mkdir "$tmp/test"
  git archive "$sha" ivik.py ivik tests/unit | tar -x -C "$tmp/test"
  echo "testing" >&2
  (cd "$tmp/test/tests/unit" && printf '%s\n' test_v0_*.py |
    xargs -P 4 -I{} sh -c 'cd ../.. && python3 -m unittest discover -s tests/unit -p {} >{}.log 2>&1 || { cat {}.log; exit 1; }' >&2) ||
    die "tests failed"
  rm -rf "$tmp/test"
  echo "building Alpha's environment" >&2
  # uv's own Python, not Ubuntu's: the 26.04 upgrade moved /usr/bin/python3 to 3.14 and left the
  # deployed environment, whose packages were for 3.12, without any of them.
  uv venv --quiet --relocatable --managed-python --python "$python" "$tmp/venv"
  uv pip sync --quiet --python "$tmp/venv/bin/python" --index https://download.pytorch.org/whl/cpu \
    --index-strategy unsafe-best-match "$tmp/deploy/alpha-requirements.lock"
  (cd "$tmp" && CUDA_VISIBLE_DEVICES='' venv/bin/python -c 'import ivik_alpha.cli, ivik_alpha.neural, ivik_alpha.reader, ivik_alpha.service') ||
    die "Alpha's code does not load"
  "$tmp/venv/bin/python" -m compileall -q -j 0 "$tmp" >/dev/null || true # some packages ship files that never compile
  echo "$sha" >"$tmp/COMMIT"
  mv -T "$tmp" "$release"
  tmp=""
}

point_to() { ln -sfn "$1" "$lib/.current.new" && mv -fT "$lib/.current.new" "$lib/current"; }

# systemd refuses to start a unit that has just crashed several times, until it is reset.
restart() {
  systemctl --user reset-failed "$1" 2>/dev/null || true
  systemctl --user restart "$1"
}

# Units that were stopped stay stopped; units that are new here get enabled and started.
start_units() {
  local u
  systemctl --user daemon-reload
  for u in "${services[@]}" "${timers[@]}"; do
    if [[ ! -e "$saved/$u" ]]; then systemctl --user enable --quiet --now "$u"
    elif [[ -e "$saved/$u.running" ]]; then restart "$u"; fi
  done
}

go_back() {
  switched=""
  echo "deploy: going back to ${previous:-the units from before}" >&2
  local f
  for f in "$release"/deploy/*.{service,timer}; do
    f="${f##*/}"
    if [[ -e "$saved/$f" ]]; then cp "$saved/$f" "$units/$f"
    else systemctl --user disable --quiet --now "$f" || true; rm -f "$units/$f"; fi
  done
  if [[ -n "$previous" ]]; then point_to "$previous"; else rm -f "$lib/current"; fi
  if [[ -n "$launcher" ]]; then ln -sfn "$launcher" "$bin/ivik-alpha"; else rm -f "$bin/ivik-alpha"; fi
  systemctl --user daemon-reload
  for f in "$saved"/*.running; do
    f="$(basename "$f" .running)"
    restart "$f" || echo "deploy: $f did not start again either" >&2
  done
}

# Ready means: this release is what runs, and the service itself says it is fine.
ready() {
  local pid
  pid="$(systemctl --user show "$1" -p MainPID --value)"
  [[ "$(readlink "/proc/$pid/cwd")" == "$release" ]] || return 1
  case "$1" in
    ivik-v0.service) (
      set -a
      IVIK_V0_SOCKET="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ivik-v0/ivik-v0.sock"
      IVIK_V0_TOKEN_FILE="$HOME/.local/share/ivik-v0/token"
      # shellcheck disable=SC1091
      [[ ! -f "$HOME/.config/ivik-v0/env" ]] || . "$HOME/.config/ivik-v0/env"
      exec /usr/bin/python3 "$release/ivik.py" api GET /v1/health/ready
    ) ;;
    ivik-alpha.service) "$release/ivik_alpha/scripts/ivik-alpha" doctor ;;
  esac
}
wait_ready() {
  local i
  for ((i = 0; i < ${READY_SECONDS:-120}; i++)); do
    ready "$1" >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

[[ -d "$release" ]] || build
[[ "$(cat "$release/COMMIT")" == "$sha" ]] || die "$release was not built from $sha"

if [[ -e "$units/ivik-v0-backup.service" && -z "${NO_SNAPSHOT:-}" ]]; then
  systemctl --user start ivik-v0-backup.service ||
    die "V0's snapshot failed, so nothing was switched. See journalctl --user -u ivik-v0-backup, or set NO_SNAPSHOT=1"
fi

saved="$(mktemp -d)"
previous="$(readlink "$lib/current" || true)"
launcher="$(readlink "$bin/ivik-alpha" || true)"
[[ ! -e "$bin/ivik-alpha" || -n "$launcher" ]] || die "$bin/ivik-alpha exists and is not a link"
for f in "$release"/deploy/*.{service,timer}; do
  f="${f##*/}"
  [[ -e "$units/$f" ]] || continue
  cp "$units/$f" "$saved/$f"
done
for u in "${services[@]}" "${timers[@]}"; do
  # A unit that crashed was meant to run. One that was stopped was not.
  case "$(systemctl --user is-active "$u" || true)" in active | activating | reloading | failed) touch "$saved/$u.running" ;; esac
done

switched=yes
point_to "${release##*/}"
cp "$release"/deploy/*.{service,timer} "$units/"
ln -sfn "$lib/current/ivik_alpha/scripts/ivik-alpha" "$bin/ivik-alpha"
start_units
for s in "${services[@]}"; do
  [[ ! -e "$saved/$s" || -e "$saved/$s.running" ]] || continue # it was stopped
  wait_ready "$s" || die "$s did not become ready (journalctl --user -u $s)"
done
switched=""
echo "deployed ${release##*/}"
