# Kiro CLI bridge for Infinitary

This branch adds an optional Linux source launcher. It uses Infinitary's Custom API and a separately supplied gateway controller. No Kiro credentials, API key, gateway runtime or internal tracing configuration are distributed here. Your team must provide the trusted integration kit containing gatewayctl.py and gateway-revision.txt. The kit sets up the upstream https://github.com/robert-mcdermott/kiro-acp-gateway engine. Keep each user's gateway restricted to loopback and use their own approved Kiro login. Kiro's hosted service processes model requests.

From the fork's kiro branch, review the source before running it. Close the installed app. Set KIRO_KIT_DIR to the absolute path of your trusted kit outside this checkout. For a new user, sign in using kiro-cli login and run the setup command once. Existing users with an already provisioned gateway skip setup.

```bash
export KIRO_KIT_DIR="$HOME/Downloads/infinitary-kiro-integration"
python3 integrations/kiro/kiro.py setup
pnpm install --frozen-lockfile
python3 integrations/kiro/kiro.py app
```

The app command starts the local gateway if its port is closed or reuses your active gateway. It uses a persistent separate profile at ~/.local/share/infinitary-kiro-pilot. This is data separation only, not an OS sandbox. In another terminal with the same KIRO_KIT_DIR and working directory, use the following commands.

```bash
python3 integrations/kiro/kiro.py models
python3 integrations/kiro/kiro.py probe --model auto
python3 integrations/kiro/kiro.py connection
```

Both probes use real requests and may consume credits. Keep the displayed key private. Under Settings → Intelligence use Custom API, Chat Completions, the displayed base URL and key, then Fetch from server. Save and select validated models for First Mate and the crew. An advertised model may fail tool calling. Auto may conceal the resolved model. Use the models command again if access changes.

Optional tracing requires an approved Arize installation and the compatible team controller. Stop the gateway first. Use the attach-arize command, restart, and verify a unique synthetic prompt in your approved project. The detach-arize command followed by a restart restores the untraced agent. No live sessions run in the public workflow. Release sync is controlled externally. Keep the kiro branch machine-managed and propose changes in the integration repository.
