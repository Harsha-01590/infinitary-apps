#!/usr/bin/env python3
"""Local Kiro launcher for the Infinitary Custom API connector (Linux)."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("Gateway redirects are refused.")


def settings(kit):
    cfg = json.loads((kit / "runtime/gateway.json").read_text())
    port = cfg["port"]
    if type(port) != int or not 1024 <= port <= 65535 or not isinstance(cfg["key"], str) or len(cfg["key"]) < 32:
        raise ValueError("Invalid local gateway configuration.")
    return f"http://127.0.0.1:{port}/v1", cfg["key"]


def catalogue(url, key):
    request = urllib.request.Request(url + "/models", headers={"Authorization": "Bearer " + key})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with client.open(request, timeout=5) as response:
        obj = json.load(response)
    models = [row["id"] for row in obj["data"] if isinstance(row,dict) and isinstance(row.get("id"),str)]
    if not models:
        raise RuntimeError("Empty catalogue. Check Kiro sign-in and provider availability.")
    return models


def launch(kit, args):
    ctl = kit / "gatewayctl.py"
    if not ctl.is_file():
        raise RuntimeError("Point KIRO_KIT_DIR at the trusted integration kit or your existing gateway folder.")
    def command(*params):
        return [sys.executable, str(ctl), *params]
    if args.action == "setup":
        rev = (kit / "gateway-revision.txt").read_text().strip()
        if not re.fullmatch("[0-9a-f]{40}",rev):
            raise ValueError("Expected a pinned gateway commit in the kit.")
        subprocess.run(command("setup","--revision",rev),cwd=kit,check=True)
        return
    if args.action in ("attach-arize","detach-arize","connection","gateway"):
        if args.action=="connection" and not sys.stdout.isatty():
            raise RuntimeError("Display credentials only in a private interactive terminal.")
        subprocess.run(command("run" if args.action=="gateway" else args.action),cwd=kit,check=True)
        return
    if args.action=="probe":
        for options in ([],["--stream"]):
            subprocess.run(command("probe","--model",args.model,*options),cwd=kit,check=True)
        return
    url,key = settings(kit)
    if args.action=="models":
        print(json.dumps(catalogue(url,key),indent=2))
        return
    proc = None
    try:
        try:
            models = catalogue(url,key)
        except urllib.error.HTTPError:
            raise RuntimeError("Gateway rejected the request. Check the selected kit and key.")
        except urllib.error.URLError as err:
            if not isinstance(err.reason,ConnectionRefusedError):
                raise
            proc = subprocess.Popen(command("run"),cwd=kit,start_new_session=True)
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError("Gateway startup failed. Check Kiro sign-in and port availability.")
                time.sleep(1)
                try:
                    models = catalogue(url,key)
                    break
                except urllib.error.HTTPError:
                    raise
                except urllib.error.URLError:
                    continue
            else:
                raise RuntimeError("Gateway did not become ready.")
        print(f"Chat Completions endpoint {url}. Advertised models: {len(models)}.", flush=True)
        print("Select Custom API in Intelligence and fetch models. Run 'connection' privately for the key.",flush=True)
        env = {k:v for k,v in os.environ.items() if not k.startswith(("KIRO_GATEWAY_","ARIZE_","GH_TOKEN","GITHUB_TOKEN","FORK_SYNC_TOKEN"))}
        profile = Path.home()/".local/share/infinitary-kiro-pilot"
        profile.mkdir(mode=0o700,parents=True,exist_ok=True)
        env["INFINITARY_USER_DATA_DIR"] = str(profile)
        subprocess.run(["pnpm","dev"],cwd=ROOT,env=env,check=True)
    finally:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid,signal.SIGINT)
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                proc.wait(timeout=5)
            except ProcessLookupError:
                pass


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["setup","gateway","models","connection","probe","app","attach-arize","detach-arize"])
    parser.add_argument("--model",default="auto")
    args=parser.parse_args()
    try:
        kit=Path(os.environ.get("KIRO_KIT_DIR","~/Downloads/infinitary-kiro-integration")).expanduser().resolve()
        launch(kit,args)
    except (RuntimeError,KeyError,ValueError,TypeError,OSError,subprocess.SubprocessError) as exc:
        sys.exit(f"Kiro launcher stopped: {exc}")
