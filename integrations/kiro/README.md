# Infinitary with Kiro CLI — laptop installation

Use your own Kiro account. No separate OpenAI or Anthropic API key is needed for this connector. Infinitary and the gateway run locally; model inference uses Kiro's hosted service. Internet access is required. Arize is optional and requires approved credentials and permission to export trace data.

## 1. Choose your operating system

| Laptop | Installation path | Validation status |
|---|---|---|
| Ubuntu 24.04 Desktop (x86-64) | Native Linux | Initial build and gateway verified; complete desktop and live integration acceptance required |
| macOS (Intel / Apple Silicon) | Native macOS | Platform-aware launcher and CI checks; clean-machine live acceptance required on each architecture |
| Windows 11 with virtualization enabled | Ubuntu 24.04 under **WSL2 + WSLg** | Linux stack inside WSL, GUI on Windows; clean-machine WSLg acceptance required |
| Native Windows gateway / Windows without WSLg | Not supported by this package | The pinned gateway uses a Unix-socket tool bridge. Do not run client.py with native Windows Python. |

This source-based pilot is not a signed .deb, .dmg or .exe. Do not disable Electron's sandbox, bypass your organization's endpoint protections, or run the application as administrator/root.

### A. Ubuntu Desktop

Open Terminal (Ctrl+Alt+T). Install basic system tools:

```bash
sudo apt update
sudo apt install -y git curl unzip ca-certificates python3 python3-venv build-essential
```

On an Ubuntu 24.04 minimal installation (especially WSL), also install Electron's desktop libraries:

```bash
sudo apt install -y libgtk-3-0t64 libasound2t64 libnss3 libgbm1 libxss1 libx11-xcb1 libdrm2 dbus-x11
```

For Ubuntu 22.04, package names differ (libgtk-3-0 and libasound2 instead of the t64 versions); verify Kiro CLI and gateway requirements before using it. Use Ubuntu 24.04 for the recommended path. Continue to Step 2.

### B. macOS

Open Terminal. Install Apple's command-line tools if needed:

```bash
xcode-select --install
```

Wait for installation. Install [Homebrew](https://brew.sh/) using its official instructions, including the shellenv step printed by the installer. If Python 3.10+ is already available, skip the Python installation.

```bash
brew install python@3.12
export PATH="$(brew --prefix python@3.12)/libexec/bin:$PATH"
python3 --version
git --version
```

Use tools for your Mac's native CPU architecture, not a mixture of Rosetta and native dependencies. The launcher does not require Linux DISPLAY on macOS and stores private runtime data in Library/Application Support. Continue to Step 2.

### C. Windows 11 — WSL2 + WSLg

This runs both Infinitary and the gateway inside a Linux distro. It is not a native Windows executable. Before starting, obtain approval to enable WSL and virtualization; see [Microsoft's WSL installation guide](https://learn.microsoft.com/windows/wsl/install) and [GUI app guide](https://learn.microsoft.com/windows/wsl/tutorials/gui-apps).

Open PowerShell as Administrator for the one-time WSL setup:

```powershell
wsl --list --online
wsl --install -d Ubuntu-24.04
```

If already installed, skip installation. Restart Windows if prompted, complete Ubuntu's first-run Linux username and password setup, then run these commands in PowerShell:

```powershell
wsl --update
wsl --list --verbose
wsl -d Ubuntu-24.04
```

Confirm the Ubuntu distro is **version 2**. If WSLg is unavailable or blocked by company policy, stop and ask IT. Use the Ubuntu terminal opened by WSL; install the system tools and Ubuntu 24.04 desktop libraries from Section A. The following commands must be in Linux, not PowerShell.

```bash
echo "$DISPLAY"
echo "$WAYLAND_DISPLAY"
```

At least one display variable should be set. Install the complete application into the Linux home directory (not /mnt/c or Downloads on C:). Use a Linux Kiro login inside this distro, even if Kiro is already installed on Windows. The optional windows-setup.ps1 helper in the ZIP opens an already installed WSL distro; it does not install WSL or a native Windows gateway.

## 2. Download the maintained application

[Open the kiro branch](https://github.com/Harsha-01590/infinitary-apps/tree/kiro) or [Download the complete source ZIP](https://github.com/Harsha-01590/infinitary-apps/archive/refs/heads/kiro.zip).

In your Ubuntu, WSL Ubuntu, or macOS terminal:

```bash
mkdir -p "$HOME/Downloads"
INSTALL_DIR=$(mktemp -d "$HOME/Downloads/infi-kiro.XXXXXX")
cd "$INSTALL_DIR"
curl -fL https://github.com/Harsha-01590/infinitary-apps/archive/refs/heads/kiro.zip -o infinitary-apps-kiro.zip
unzip infinitary-apps-kiro.zip
cd infinitary-apps-kiro
pwd
```

Keep the path printed by pwd for the next terminal. If using the browser ZIP instead, extract it and open a terminal inside the folder that contains package.json. In WSL always extract under your Linux home.

## 3. Install and launch (first run)

Run the guided setup once:

```bash
bash integrations/kiro/setup.sh
```

On Windows WSLg, or Linux with a hidden/blank window, try:

```bash
bash integrations/kiro/setup.sh --safe-display
```

The setup asks before installing missing per-user Node.js 24, the exact pnpm version from package.json, uv and Kiro CLI. The official sources are [NVM](https://github.com/nvm-sh/nvm), [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Kiro](https://kiro.dev/docs/cli/). It then checks your Kiro login and prompts for authentication if needed. If a Kiro login or installation is blocked by company policy, contact IT. Do not copy someone else's tokens.

Already have Git, Python 3.10+, Node.js 24+, the declared pnpm version, uv and Kiro CLI? Authenticate if needed, then start directly:

```bash
kiro-cli whoami
bash integrations/kiro/start.sh check
bash integrations/kiro/start.sh
```

If not logged in, run kiro-cli login. The reference gateway uses Kiro CLI 3.13.0 with ACP V2; newer CLI releases must be validated. setup.sh --no-start installs prerequisites but does not start services.

The launcher downloads the pinned [gateway engine](https://github.com/robert-mcdermott/kiro-acp-gateway) at the commit in gateway-revision.txt, installs locked dependencies, generates a private local key, launches the gateway and starts Infinitary's Electron desktop. First run can take several minutes. Keep the terminal open. Close existing Infinitary instances and stop older gateways on port 8002 before starting.

## 4. Connect Infinitary to Kiro (one time)

Once the app window opens and the terminal says Gateway ready, open a second private terminal in the same extracted directory.

```bash
curl http://127.0.0.1:8002/health
bash integrations/kiro/start.sh connection
```

A healthy gateway returns status ok, backend kiro-cli-acp and engine v2. Copy the generated local key privately. In the Infinitary window:

1. Open Settings → Intelligence → Custom API.
2. Name the connection Kiro CLI; choose Chat Completions.
3. Enter base URL http://127.0.0.1:8002/v1 (same address inside WSL).
4. Paste the generated local key and fetch models.
5. Save one available model that passes the app's tool-call validation. Assign that connection to First Mate and crew difficulty levels. Disable unintended provider fallback in the app's settings.
6. Never share the generated key. The gateway is bound to loopback only.

If auto fails tool validation, try another advertised model. The user's subscription determines available models; an advertised model is not proof it can complete all tool tasks.

## 5. Test that tasks execute through Kiro

In a second private terminal in the same app folder:

```bash
bash integrations/kiro/start.sh models
bash integrations/kiro/start.sh probe --model auto
```

Use an available model ID instead if necessary. The probe consumes Kiro usage and verifies a streaming tool-call/result round trip, not Infinitary itself.

In Infinitary send a unique prompt such as "Reply with LAPTOP-4918 and the result of 7 × 8." Look for a new Kiro turn in the gateway terminal and check the answer. Also run a multi-step tool task in a disposable project. Do not test with sensitive repositories. Check the actual Kiro response, not just an HTTP 200.

## 6. Optional Arize observability (approved internal users)

The approved private Arize harness and patches are at [Ideas in Action / Arize](https://github.com/technoidentity/ideas-in-action/tree/infinitary-kiro/infinitary-kiro/arize). Access to the private repository is required. The public fork contains the attachment adapter, not private package files. Use the Arize installer on the same Linux/WSL or macOS account that runs Kiro. Compatibility must be checked on that OS; do not run the POSIX installer in Windows PowerShell.

Download the organization branch, extract it privately (inside Linux home for WSL), navigate to its infinitary-kiro/arize folder and read its README. Follow its Python 3.12 instructions and configure your own approved Arize Space ID/API key, e.g. copy .env.example to .env if provided and edit it privately. Keep credentials out of Git and chat.

```bash
export ARIZE_ENV_FILE="$PWD/.env"
bash install-on-this-machine.sh
```

The upstream installer may alter the default Kiro agent. Review and use only approved hooks. After a successful normal gateway request provisions the base agent, quit Infinitary and stop the launcher. Return to the application root:

```bash
bash integrations/kiro/start.sh attach-arize
bash integrations/kiro/start.sh
```

Use --safe-display if needed. The selected harness agent should be infi-kiro-traced-mcp. The adapter checks the compatibility of installed hooks and refuses arbitrary changes. If it rejects the format, ask the maintainer; do not bypass the guard.

Repeat a unique prompt in Infinitary and find its actual input/output, tool traces, latency and any reported model or usage fields in the appropriate Arize project. Token counts, selected models or credit usage can be absent. Do not infer zero or actual billing; verify charges with the provider. Prompts and sensitive code can be exported; enable only under your organization's policy.

To disable the attached tracing agent, stop the launcher and run:

```bash
bash integrations/kiro/start.sh detach-arize
bash integrations/kiro/start.sh
```

This does not remove separate global hooks installed by the Arize package.

## 7. Daily use and troubleshooting

From the app folder run bash integrations/kiro/start.sh. Quit the application and stop its launcher with Ctrl+C. The same local key and desktop profile are reused. For Linux/WSL they live under ~/.local/share/infinitary-kiro-client; on macOS under ~/Library/Application Support/infinitary-kiro-client. Never upload these directories.

| Problem | What to do |
|---|---|
| Missing tool or wrong pnpm | Run setup.sh --no-start; see Step 1 for system prerequisites |
| Port 8002 occupied | Quit the previous gateway from its own terminal; rerun start.sh check |
| No Kiro models | Check kiro-cli whoami, provider access and gateway log |
| Missing/blank desktop window | Stop the launcher; run bash integrations/kiro/start.sh --safe-display. This passes X11 and disable-gpu flags on Linux, disable-gpu on macOS. It is a fallback, not a guarantee. |
| WSL no display | Use WSL2 + WSLg; verify display variables and consult IT |
| Gateway health OK but app task fails | Check actual tool probe, model compatibility, app provider selection and logs |
| Gateway revision differs | Preserve local state and ask the maintainer to test the engine migration |
| Arize missing trace | Verify the selected traced agent and new real prompt; check the installed harness log without sharing secrets |

Port 8002 is the API, not a browser app. The renderer development port (often 5573) is not a supported standalone web UI.

## 8. Updates and acceptance

The private maintainer workflow checks official stable Infinitary releases every two hours when enabled. It applies the reviewed launcher overlay, runs Linux/macOS unit tests and builds on Linux, macOS Intel and Apple Silicon; it validates the WSL PowerShell helper's syntax on a Windows runner. It does not launch a real Windows WSLg desktop or authenticate with Kiro/Arize in CI. A failed check prevents publication. Private runner minutes may be billed.

Download and extract a fresh fork ZIP to upgrade, or use a tested immutable build tag/commit. Existing desktop installations are not updated automatically. Review the new release and test live interaction, tool calls, Arize and a desktop restart on the target computer before using it with real work. Native Windows support and signed OS installers remain separate milestones.
