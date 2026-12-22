#!/usr/bin/env python3
"""Local Infinitary/Kiro integration controller. Requires Python >= 3.10."""
from __future__ import annotations
import argparse
import copy
import json
import os
import secrets
import shutil
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
def data_dir(platform=None, home=None):
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else Path(home)
    if platform == "darwin":
        return home / "Library" / "Application Support" / "infinitary-kiro-client"
    return home / ".local" / "share" / "infinitary-kiro-client"


DATA = data_dir()
STATE = DATA / "runtime"
ENGINE = DATA / "engine"
CONFIG = STATE / "gateway.json"
REFERENCE = "https://github.com/robert-mcdermott/kiro-acp-gateway.git"
BASE_AGENT = "kiro-gateway-harness-mcp"
TRACED_AGENT = "infi-kiro-traced-mcp"
V2_HOOKS = {"agentSpawn", "userPromptSubmit", "preToolUse", "postToolUse", "stop"}


class IntegrationError(RuntimeError):
    pass


def read_json(path):
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise IntegrationError(f"Cannot read valid JSON from {path}") from e
    if not isinstance(value, dict):
        raise IntegrationError(f"Expected a JSON object in {path}")
    return value


def private_write(path, value, *, replace=False):
    # Never follow an existing symlink or silently overwrite a user file.
    data = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    if replace:
        temp = path.with_name(f".{path.name}.{secrets.token_hex(6)}")
        try:
            private_write(temp, value)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        with os.fdopen(os.open(path, flags, 0o600), "w") as fp:
            fp.write(data)


def command(*argv, cwd=None, env=None, capture=False):
    result = subprocess.run(argv, cwd=cwd, env=env, check=True,
                            text=True, stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else ""


def env_for(cfg):
    # Ignore stale gateway env vars from the other gateway's terminal.
    env = {k: v for k, v in os.environ.items() if not k.startswith("KIRO_GATEWAY_")}
    workspace = str(STATE / "workspace")
    env.update({
        "KIRO_GATEWAY_HOST": "127.0.0.1",
        "KIRO_GATEWAY_PORT": str(cfg["port"]),
        "KIRO_GATEWAY_API_KEY": cfg["key"],
        "KIRO_GATEWAY_WORKSPACE": workspace,
        "KIRO_GATEWAY_ALLOWED_WORKSPACES": workspace,
        "KIRO_GATEWAY_ENGINE": "v2",
        "KIRO_GATEWAY_HARNESS_ENGINE": "v2",
        "KIRO_GATEWAY_TOOL_MODE": "mcp",
        "KIRO_GATEWAY_PERMISSIONS": "deny",
        "KIRO_GATEWAY_HARNESS_PERMISSIONS": "deny",
        "KIRO_GATEWAY_MODEL_FALLBACK": "false",
        "KIRO_GATEWAY_HARNESS_AGENT_MCP": cfg.get("harness_agent", BASE_AGENT),
        "KIRO_GATEWAY_PROVISION_HARNESS_AGENT": "true",
        "ARIZE_VERBOSE": env.get("ARIZE_VERBOSE", "false"),
    })
    return env


def load_config():
    cfg = read_json(CONFIG)
    try:
        if not isinstance(cfg["port"], int) or not 1024 <= cfg["port"] <= 65535:
            raise ValueError()
        if not isinstance(cfg["key"], str) or len(cfg["key"]) < 32:
            raise ValueError()
        if cfg.get("harness_agent") not in (BASE_AGENT, TRACED_AGENT):
            raise ValueError()
    except (KeyError, ValueError):
        raise IntegrationError("Invalid local runtime configuration; inspect gateway.json privately.")
    return cfg


def setup(port):
    for binary in ("git", "uv", "kiro-cli"):
        if not shutil.which(binary):
            raise IntegrationError(f"Install or place {binary} on PATH first.")
    STATE.mkdir(mode=0o700, exist_ok=True)
    if STATE.is_symlink():
        raise IntegrationError("Runtime must not be a symlink.")
    os.chmod(STATE, 0o700)
    (STATE / "workspace").mkdir(mode=0o700, exist_ok=True)
    if not (ENGINE / ".git").is_dir():
        raise IntegrationError("Missing pinned engine. Run bash integrations/kiro/start.sh.")
    commit = command("git", "rev-parse", "HEAD", cwd=ENGINE, capture=True)
    previous = read_json(CONFIG) if CONFIG.exists() else None
    if previous and previous.get("engine_revision") != commit:
        raise IntegrationError("Engine revision changed. Review and test in a separate package directory.")
    print(f"Engine revision: {commit}")
    command("uv", "sync", "--locked", cwd=ENGINE)
    if not previous:
        private_write(CONFIG, {"port": port, "key": secrets.token_urlsafe(36),
                               "engine_revision": commit, "harness_agent": BASE_AGENT})
    print("Local gateway configuration ready.")
    print("The API key is stored privately in runtime/gateway.json.")


def verify_revision(cfg):
    commit = command("git", "rev-parse", "HEAD", cwd=ENGINE, capture=True)
    if commit != cfg.get("engine_revision"):
        raise IntegrationError("Engine commit differs from the recorded revision.")
    status = command("git", "status", "--porcelain", "--untracked-files=no", cwd=ENGINE, capture=True)
    if status:
        raise IntegrationError("Tracked engine changes detected. Review them before running.")


def run():
    cfg = load_config()
    verify_revision(cfg)
    if (ENGINE / ".env").exists():
        raise IntegrationError("Remove or relocate engine/.env yourself to avoid conflicting settings.")
    if cfg["harness_agent"] == TRACED_AGENT and not (Path.home()/".kiro"/"agents"/f"{TRACED_AGENT}.json").is_file():
        raise IntegrationError("Traced agent is missing. Run detach-arize or restore the file.")
    print(f"Starting local MCP gateway: http://127.0.0.1:{cfg['port']}/v1", flush=True)
    print(f"Harness agent: {cfg['harness_agent']} (V2, MCP bridge)", flush=True)
    # Explicit empty env file disables discovery of a different global gateway config.
    # The controlled environment above supplies every required setting.
    empty_env = STATE / "isolated.env"
    if empty_env.is_symlink():
        raise IntegrationError("The isolated env file must not be a symlink.")
    if not empty_env.exists():
        with os.fdopen(os.open(empty_env, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"):
            pass
    if not empty_env.is_file() or empty_env.read_bytes():
        raise IntegrationError("runtime/isolated.env must be empty to avoid inherited overrides.")
    # No key on command line; no existing .env or default agent changes.
    command("uv", "run", "--locked", "kiro-gateway", "--env-file", str(empty_env),
            "--port", str(cfg["port"]), cwd=ENGINE, env=env_for(cfg))


def build_traced_agent(base, source):
    if base.get("hooks"):
        raise IntegrationError("The base MCP agent already has hooks. Review manually instead of replacing them.")
    tools = base.get("tools")
    if not isinstance(tools, list) or set(tools) != {"@harness"}:
        raise IntegrationError("Expected the MCP gateway's restricted @harness agent. Refusing to change tools.")
    hooks = source.get("hooks")
    exe = Path.home() / ".arize/harness/venv/bin/arize-hook-kiro"
    if isinstance(hooks, list):
        # Kiro 3.x can flatten a legacy map, preserving its original V2 triggers.
        # Only recognize the exact, five-command form observed on the pilot machine.
        converted = {}
        for h in hooks:
            if (not isinstance(h, dict) or set(h) != {"name", "trigger", "action", "timeout"}
                    or not isinstance(h["trigger"], str) or h["trigger"] not in V2_HOOKS
                    or h["trigger"] in converted or h["timeout"] != 10
                    or h["action"] != {"type":"command", "command":str(exe)}):
                raise IntegrationError("Unexpected Arize hook array. No automatic conversion.")
            converted[h["trigger"]] = [{"command": shlex.quote(str(exe))}]
        if set(converted) != V2_HOOKS:
            raise IntegrationError("Expected all five legacy Arize triggers.")
        hooks = converted
    if not isinstance(hooks, dict) or not {"agentSpawn", "userPromptSubmit", "stop"}.issubset(hooks) or not set(hooks).issubset(V2_HOOKS):
        raise IntegrationError("Expected V2 hook map or five known migrated command hooks.")
    for event, entries in hooks.items():
        if not isinstance(entries, list) or not entries:
            raise IntegrationError(f"Unexpected hook list for {event}.")
        for entry in entries:
            if (not isinstance(entry, dict) or set(entry) - {"command","matcher","timeout_ms"}
                    or entry.get("command") != shlex.quote(str(exe))):
                raise IntegrationError(f"Non-standard hook in {event}. Inspect locally.")
    new = copy.deepcopy(base)
    new["name"] = TRACED_AGENT
    new["description"] = "Infinitary MCP bridge with locally installed Arize V2 hooks"
    new["hooks"] = copy.deepcopy(hooks)
    return new


def attach_arize():
    cfg = load_config()
    agents = Path.home() / ".kiro" / "agents"
    src = agents / "arize-traced.json"
    base_path = agents / f"{BASE_AGENT}.json"
    if not src.is_file() or not base_path.is_file():
        raise IntegrationError("Both arize-traced.json and kiro-gateway-harness-mcp.json must exist. Start the untraced gateway once to provision its base agent.")
    exe = Path.home() / ".arize/harness/venv/bin/arize-hook-kiro"
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise IntegrationError("Local Arize hook executable is missing or not executable.")
    new = build_traced_agent(read_json(base_path), read_json(src))
    target = agents / f"{TRACED_AGENT}.json"
    if target.exists():
        if target.is_symlink() or read_json(target) != new:
            raise IntegrationError(f"{target} already exists with different contents. Refusing to overwrite.")
    else:
        private_write(target, new)
    cfg["harness_agent"] = TRACED_AGENT
    private_write(CONFIG, cfg, replace=True)
    print("Created/selected a separate traced MCP agent. Original agents are unchanged. Restart gateway and repeat the probe; verify Arize manually.")


def detach_arize():
    cfg = load_config()
    cfg["harness_agent"] = BASE_AGENT
    private_write(CONFIG, cfg, replace=True)
    print("Tracing selection disabled. Restart gateway. Your original Arize agent remains untouched.")


def url_for(cfg, path):
    return f"http://127.0.0.1:{cfg['port']}{path}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise IntegrationError("Refusing a redirected gateway request.")


def request(cfg, path, payload=None):
    req = urllib.request.Request(url_for(cfg, path),
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": "Bearer " + cfg["key"], "Content-Type": "application/json"})
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        return client.open(req, timeout=150)
    except HTTPError as e:
        # Do not print raw prompt content or secrets from unknown error payloads.
        raise IntegrationError(f"{path}: HTTP {e.code}; inspect the gateway console locally.") from e
    except URLError as e:
        raise IntegrationError(f"{path}: connection failed: {e.reason}") from e


def json_request(cfg, path, payload=None):
    with request(cfg, path, payload) as response:
        return json.load(response)


def read_completion(cfg, payload):
    if not payload["stream"]:
        result = json_request(cfg, "/v1/chat/completions", payload)
        choice = result["choices"][0]
        return choice["message"], choice.get("finish_reason"), result.get("kiro")
    text = []
    calls = {}
    finish = None
    done = False
    meta = None
    with request(cfg, "/v1/chat/completions", payload) as response:
        for raw in response:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            value = line[5:].strip()
            if value == "[DONE]":
                done = True
                break
            obj = json.loads(value)
            if obj.get("error"):
                raise IntegrationError("Streaming gateway returned an error.")
            if obj.get("kiro"):
                meta = obj["kiro"]
            for choice in obj.get("choices") or []:
                if choice.get("index", 0) != 0:
                    continue
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
                delta = choice.get("delta") or {}
                if isinstance(delta.get("content"), str):
                    text.append(delta["content"])
                for item in delta.get("tool_calls") or []:
                    entry = calls.setdefault(item.get("index", 0),
                        {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    entry["id"] += item.get("id") or ""
                    func = item.get("function") or {}
                    for key in ("name", "arguments"):
                        entry["function"][key] += func.get(key) or ""
    if not done or not finish:
        raise IntegrationError("Incomplete SSE stream (missing finish reason or [DONE]).")
    msg = {"role": "assistant", "content": "".join(text) or None}
    if calls:
        msg["tool_calls"] = [calls[i] for i in sorted(calls)]
    return msg, finish, meta


def probe(cfg, model, stream=False):
    models = json_request(cfg, "/v1/models")
    available = [x["id"] for x in models.get("data", []) if isinstance(x, dict) and x.get("id")]
    if model not in available:
        raise IntegrationError(f"Model {model!r} not advertised. Available: {', '.join(available)}")
    reference = "INFI-KIRO-" + secrets.token_hex(5)
    result_secret = "PROBE-RESULT-" + secrets.token_hex(10)
    name = "read_probe_value"
    tools = [{"type": "function", "function": {"name": name,
              "description": "Returns a generated verification value. Call exactly once with the given reference.",
              "parameters": {"type": "object", "properties": {"reference": {"type": "string"}},
                             "required": ["reference"], "additionalProperties": False}}}]
    messages = [{"role": "user", "content":
        f"Call read_probe_value exactly once with reference {reference}. "
        "After the tool returns, reply with the exact value returned by the tool, and nothing else."}]
    payload = {"model": model, "stream": stream, "messages": messages, "tools": tools,
               "tool_choice": {"type": "function", "function": {"name": name}}}
    print(f"Trace reference: {reference}; mode: {'stream' if stream else 'JSON'}", flush=True)
    first, finish, meta1 = read_completion(cfg, payload)
    calls = first.get("tool_calls") or []
    if finish != "tool_calls" or len(calls) != 1:
        raise IntegrationError("FAIL: did not receive exactly one completed client tool call.")
    call = calls[0]
    if not call.get("id") or call.get("function", {}).get("name") != name:
        raise IntegrationError("FAIL: invalid client tool name or missing call ID.")
    try:
        args = json.loads(call["function"]["arguments"])
    except (ValueError, KeyError) as e:
        raise IntegrationError("FAIL: tool call arguments are not valid JSON.") from e
    if args != {"reference": reference}:
        raise IntegrationError("FAIL: tool call did not preserve exact requested argument.")
    print("PASS: client tool call returned with correct argument and ID.", flush=True)
    # The generated result was NEVER in the original prompt. It is returned only now.
    continuation = [*messages, {"role": "assistant", "content": first.get("content"), "tool_calls": calls},
                    {"role": "tool", "tool_call_id": call["id"], "content": result_secret}]
    second, finish2, meta2 = read_completion(cfg, {**payload, "messages": continuation, "tool_choice": "auto"})
    if finish2 != "stop" or second.get("tool_calls") or result_secret not in (second.get("content") or ""):
        raise IntegrationError("FAIL: model did not complete with the returned client tool value.")
    print("PASS: result traveled back through the gateway and completed the turn.")
    if isinstance(meta1, dict) and isinstance(meta2, dict):
        s1, s2 = meta1.get("session_id"), meta2.get("session_id")
        if s1 and s2:
            print("Gateway-reported ACP session continuity:", "same session" if s1 == s2 else "different sessions (investigate)")
    print(f"Find {reference} in Arize to verify CLI-side tracing. Probe success does not prove Infinitary integration or actual billing.")
    return reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("run")
    sub.add_parser("attach-arize", help="Opt-in: copy compatible V2 hooks to a new MCP agent")
    sub.add_parser("detach-arize", help="Restore untraced MCP-agent selection (no deletion)")
    sub.add_parser("models")
    p = sub.add_parser("probe", help="Real two-request client tool-call round trip; consumes Kiro usage")
    p.add_argument("--model", default="auto")
    p.add_argument("--stream", action="store_true")
    sub.add_parser("connection", help="Print URL and key privately to this terminal")
    args = parser.parse_args()
    try:
        if args.action == "run":
            run()
        elif args.action == "attach-arize":
            attach_arize()
        elif args.action == "detach-arize":
            detach_arize()
        elif args.action == "models":
            for m in json_request(load_config(), "/v1/models").get("data", []):
                print(m["id"])
        elif args.action == "connection":
            if not sys.stdout.isatty():
                raise IntegrationError("Display credentials only in a private interactive terminal.")
            cfg = load_config()
            print("Base URL:", url_for(cfg, "/v1"))
            print("API key (keep private):", cfg["key"])
        elif args.action == "probe":
            probe(load_config(), args.model, args.stream)
    except (IntegrationError, subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
