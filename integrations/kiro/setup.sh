#!/usr/bin/env bash
# Guided per-user installation. Run from a trusted copy of the published ZIP.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
HERE="$PWD"
APP="$(cd ../.. && pwd)"
no_start=false
safe=false
for opt in "$@"; do
  case "$opt" in
    --no-start) no_start=true ;;
    --safe-display) safe=true ;;
    --help|-h) echo 'Usage: bash integrations/kiro/setup.sh [--no-start] [--safe-display]'; exit 0 ;;
    *) echo "Unknown option: $opt" >&2; exit 2 ;;
  esac
done
case "$(uname -s)" in
  Linux|Darwin) ;;
  *) echo "Use Ubuntu (Windows: Ubuntu under WSL2) or macOS. See README.md." >&2; exit 1 ;;
esac
if [ "$(id -u)" -eq 0 ]; then
  echo "Run setup as your normal desktop user, without sudo." >&2; exit 1
fi
. "$HERE/env.sh"
for tool in curl git python3; do
  command -v "$tool" >/dev/null || { echo "Install base prerequisites in the README first: missing $tool" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || { echo 'Python 3.10+ required. See README.' >&2; exit 1; }
[ -f "$APP/package.json" ] && [ -f "$APP/pnpm-lock.yaml" ] || { echo 'Extract the entire kiro branch ZIP.' >&2; exit 1; }
if [ ! -t 0 ]; then echo 'Run setup in an interactive terminal.' >&2; exit 1; fi
echo "This setup installs missing user-level Node.js 24, pnpm, uv and Kiro CLI using official installers."
echo "It may update your per-user pnpm version and prompt for Kiro login."
printf 'Proceed? [y/N] '
read -r answer
case "$answer" in y|Y|yes|YES) ;; *) echo 'Cancelled.'; exit 1 ;; esac
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
fetch() { curl -fLsS --proto '=https' --tlsv1.2 "$1" -o "$2"; }
if ! command -v node >/dev/null || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 24 ? 1 : 0)'; then
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if [ ! -s "$NVM_DIR/nvm.sh" ]; then
    fetch https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh "$work/nvm.sh"
    bash "$work/nvm.sh"
  fi
  set +u
  . "$NVM_DIR/nvm.sh"
  nvm install 24
  nvm use 24
  set -u
fi
if ! command -v uv >/dev/null; then
  fetch https://astral.sh/uv/install.sh "$work/uv.sh"
  sh "$work/uv.sh"
fi
if ! command -v kiro-cli >/dev/null; then
  fetch https://cli.kiro.dev/install "$work/kiro.sh"
  bash "$work/kiro.sh"
fi
export PATH="$HOME/.local/bin:$PATH"
cd "$APP"
version=$(node -e 'const m = /^pnpm@(\d+\.\d+\.\d+)(?:\+sha[0-9]+\.[a-fA-F0-9]+)?$/.exec(require("./package.json").packageManager || ""); if (!m) process.exit(1); console.log(m[1]);')
if ! command -v pnpm >/dev/null || [ "$(pnpm --version)" != "$version" ]; then
  npm install --global --prefix "$HOME/.local" "pnpm@$version"
  hash -r
fi
[ "$(pnpm --version)" = "$version" ] || { echo 'Resolve pnpm version mismatch; see README.' >&2; exit 1; }
kiro-cli whoami || { kiro-cli login; kiro-cli whoami; }
if $no_start; then
  echo 'Prerequisites ready. Run bash integrations/kiro/start.sh from the application directory.'
  exit 0
fi
if $safe; then bash "$HERE/start.sh" --safe-display; else bash "$HERE/start.sh"; fi
