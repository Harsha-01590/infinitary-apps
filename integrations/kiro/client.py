"""Linux, macOS and WSLg desktop pilot. Start a pinned local gateway and Infinitary."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess as sp
import sys

if sys.platform == "win32":
    raise SystemExit("Native Windows is not supported by the pinned Unix-socket gateway. Follow the README for Windows 11 + Ubuntu WSL2.")
import fcntl
import tempfile
import time
import urllib.error
import urllib.request

import gatewayctl as g

ROOT = Path(__file__).resolve().parent
APP = ROOT.parents[1]
ENGINE_REV = (ROOT / "gateway-revision.txt").read_text().strip()
PORT = 8002


def check_display(platform=None, env=None):
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    if platform == "darwin":
        return
    if platform.startswith("linux"):
        if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
            raise RuntimeError("Run in a Linux desktop terminal, or Windows WSL2 with WSLg running.")
        return
    raise RuntimeError("Unsupported platform. Use Ubuntu, macOS, or Windows 11 with Ubuntu WSL2.")


def desktop_command(safe_display=False, platform=None):
    platform = sys.platform if platform is None else platform
    if not safe_display:
        return ["pnpm", "dev"]
    if platform.startswith("linux"):
        return ["node", "scripts/dev.ts", "--", "--ozone-platform=x11", "--disable-gpu"]
    if platform == "darwin":
        return ["node", "scripts/dev.ts", "--", "--disable-gpu"]
    raise RuntimeError("Unsupported display mode.")


def check():
    check_display()
    missing = [x for x in ("git", "uv", "node", "pnpm", "kiro-cli") if not shutil.which(x)]
    if missing:
        raise RuntimeError("Install these programs first — " + ", ".join(missing))
    if int(g.command("node", "-p", "process.versions.node.split('.')[0]", capture=True)) < 24:
        raise RuntimeError("Use Node.js 24 or newer for this pilot.")
    if sp.run(["kiro-cli", "whoami"], stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode:
        raise RuntimeError("Sign in with kiro-cli login and verify with kiro-cli whoami.")
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", PORT))
            s.listen(1)
        except OSError as exc:
            raise RuntimeError("Port 8002 unavailable. Close the previous gateway or client before starting this one.") from exc
    print("Local prerequisites passed. Downloads and AI access are checked separately.", flush=True)


def source(path, repo, rev):
    if not re.fullmatch("[a-f0-9]{40}", rev):
        raise RuntimeError("Invalid pinned revision.")
    if path.is_symlink():
        raise RuntimeError(f"Refusing symlink at {path}")
    if not path.exists():
        print("Downloading", path.name, rev, flush=True)
        with tempfile.TemporaryDirectory(dir=g.DATA) as tmp:
            staging = Path(tmp) / "checkout"
            g.command("git", "clone", "--no-checkout", repo, str(staging))
            g.command("git", "checkout", "--detach", rev, cwd=staging)
            staging.rename(path)
    if not (path / ".git").is_dir() or g.command("git", "rev-parse", "HEAD", cwd=path, capture=True) != rev:
        raise RuntimeError(f"Unexpected version in {path.name}. The pinned engine differs. Preserve local data and ask the maintainer to review the upgrade.")
    if g.command("git", "status", "--porcelain", "--untracked-files=no", cwd=path, capture=True):
        raise RuntimeError(f"Tracked files changed in {path.name}. Preserve your changes and use a fresh copy.")


def setup():
    check()
    files = [APP / f for f in ("package.json", "pnpm-lock.yaml", "pnpm-workspace.yaml")]
    if not all(p.is_file() for p in files) or "dev" not in json.loads(files[0].read_text()).get("scripts", {}):
        raise RuntimeError("Extract the entire Infinitary kiro branch ZIP, including its package files.")
    manager = json.loads(files[0].read_text()).get("packageManager", "")
    version = re.fullmatch(r"pnpm@(\d+\.\d+\.\d+)(?:\+sha[0-9]+\.[a-fA-F0-9]+)?", manager)
    if not version:
        raise RuntimeError("Unexpected packageManager in package.json. Ask the maintainer to review this release.")
    if g.command("pnpm", "--version", capture=True) != version.group(1):
        raise RuntimeError("Install the pnpm version declared by package.json using bash integrations/kiro/setup.sh --no-start.")
    fingerprint = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
    source(g.ENGINE, g.REFERENCE, ENGINE_REV)
    if not g.CONFIG.exists() or not (g.ENGINE / ".venv").is_dir():
        g.setup(PORT)
    cfg = g.load_config()
    if cfg["port"] != PORT or cfg["engine_revision"] != ENGINE_REV:
        raise RuntimeError("Unexpected gateway configuration. Ask the maintainer to review the saved engine pin and port.")
    marker = APP / "node_modules" / ".infi-kiro-installed"
    if not (APP / "node_modules").is_dir() or not marker.exists() or marker.read_text() != fingerprint:
        print("Installing Infinitary dependencies. This can take several minutes.", flush=True)
        g.command("pnpm", "install", "--frozen-lockfile", cwd=APP)
        marker.write_text(fingerprint)
    return cfg


def catalogue(cfg):
    req = urllib.request.Request(g.url_for(cfg, "/v1/models"), headers={"Authorization": "Bearer " + cfg["key"]})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), g.NoRedirect())
    with client.open(req, timeout=5) as response:
        models = json.load(response).get("data", [])
    if not any(isinstance(m,dict) and m.get("id") for m in models):
        raise RuntimeError("No available models. Check your Kiro login.")
    return len(models)


def launch(cfg, safe_display=False):
    proc = sp.Popen([sys.executable, "-B", str(ROOT / "gatewayctl.py"), "run"], cwd=ROOT, start_new_session=True)
    try:
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            time.sleep(1)
            if proc.poll() is not None:
                raise RuntimeError("Gateway exited during startup. Review the preceding local output.")
            try:
                count = catalogue(cfg)
                break
            except urllib.error.HTTPError as e:
                if e.code not in (502, 503, 504):
                    raise RuntimeError(f"Model discovery returned HTTP {e.code}. Check your Kiro account.") from e
            except (urllib.error.URLError, TimeoutError):
                continue
        else:
            raise RuntimeError("Gateway took too long to return a model list.")
        print(f"Gateway ready. {count} model entries. In a second private terminal run bash integrations/kiro/start.sh connection from this folder.", flush=True)
        profile = g.STATE / "desktop"
        profile.mkdir(mode=0o700, exist_ok=True)
        g.command(*desktop_command(safe_display), cwd=APP, env=dict(os.environ, INFINITARY_USER_DATA_DIR=str(profile)))
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGINT)
                proc.wait(timeout=15)
            except sp.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=5)
            except ProcessLookupError:
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="start", choices=["start", "check", "connection", "models", "probe", "attach-arize", "detach-arize"])
    parser.add_argument("--model", default="auto", help="Model for probe")
    parser.add_argument("--safe-display", action="store_true", help="Use explicit X11/software display flags on Linux, disable GPU on macOS")
    args = parser.parse_args()
    if args.safe_display and args.action != "start":
        parser.error("--safe-display applies to start only")
    os.umask(0o077)
    for key in list(os.environ):
        if key.startswith(("KIRO_GATEWAY_", "ARIZE_", "GH_TOKEN", "GITHUB_TOKEN", "FORK_SYNC_TOKEN", "KIRO_ACP_", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")):
            del os.environ[key]
    if os.geteuid() == 0:
        raise RuntimeError("Use a normal desktop account without sudo.")
    if args.action == "check":
        check()
        return
    g.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    if g.DATA.is_symlink() or g.DATA.stat().st_uid != os.geteuid() or g.STATE.is_symlink():
        raise RuntimeError("Unsafe client data directory.")
    g.DATA.chmod(0o700)
    if args.action in ("connection", "models", "probe"):
        if not g.CONFIG.exists():
            raise RuntimeError("Start the client first with bash integrations/kiro/start.sh.")
        cmd = [sys.executable, "-B", str(ROOT / "gatewayctl.py"), args.action]
        if args.action == "probe":
            cmd += ["--model", args.model, "--stream"]
        sp.run(cmd, check=True)
        return
    with open(g.DATA / ".client.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Quit this client before restarting or changing the agent.")
        if args.action == "start":
            launch(setup(), args.safe_display)
        elif args.action == "attach-arize":
            g.attach_arize()
        else:
            g.detach_arize()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as e:
        sys.exit(f"Client stopped — {e}")
