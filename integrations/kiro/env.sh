# Shared per-user tool paths for the setup and launcher scripts.
# Do not load arbitrary login-shell code.
export PATH="$HOME/.local/bin:$PATH"
if ! command -v node >/dev/null || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 24 ? 1 : 0)' >/dev/null 2>&1; then
  if [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
    export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
    # NVM may return nonzero when the current default is not installed.
    set +u
    . "$NVM_DIR/nvm.sh"
    nvm use 24 >/dev/null 2>&1 || true
    set -u
  fi
fi
if [ "$(uname -s)" = Darwin ] && { ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' >/dev/null 2>&1; }; then
  if command -v brew >/dev/null && prefix=$(brew --prefix python@3.12 2>/dev/null); then
    export PATH="$prefix/libexec/bin:$prefix/bin:$PATH"
  fi
fi
# Prefer the per-user pnpm installed by setup.sh.
export PATH="$HOME/.local/bin:$PATH"
