import os
import pty
import select
import time
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import client


class ClientTest(unittest.TestCase):
    def test_no_external_kit(self):
        self.assertEqual(client.APP, Path(__file__).resolve().parents[2])
        self.assertRegex(client.ENGINE_REV, r"^[0-9a-f]{40}$")
        self.assertTrue((client.ROOT / "gatewayctl.py").is_file())
        self.assertFalse(client.g.DATA.is_relative_to(client.ROOT))

    def test_extracted_archive(self):
        with tempfile.TemporaryDirectory(prefix="Extracted ZIP ") as tmp:
            dest = Path(tmp) / "integrations/kiro"
            shutil.copytree(client.ROOT, dest)
            result = subprocess.run(["bash","integrations/kiro/start.sh","--help"],cwd=tmp,
                                    text=True,capture_output=True,check=True)
            self.assertIn("connection",result.stdout)

    def test_wrong_pin_stops_before_install(self):
        with patch.object(client.g, "command") as cmd, self.assertRaises(RuntimeError):
            client.source(client.g.ENGINE, client.g.REFERENCE, "main")
        cmd.assert_not_called()

    def test_display_platforms(self):
        client.check_display("darwin", {})
        client.check_display("linux", {"DISPLAY": ":0"})
        client.check_display("linux", {"WAYLAND_DISPLAY": "wayland-0"})
        with self.assertRaisesRegex(RuntimeError, "WSLg"):
            client.check_display("linux", {})
        with self.assertRaisesRegex(RuntimeError, "Unsupported platform"):
            client.check_display("win32", {})
        self.assertEqual(client.desktop_command(), ["pnpm", "dev"])
        self.assertEqual(client.desktop_command(True,"linux")[-2:], ["--ozone-platform=x11","--disable-gpu"])
        self.assertEqual(client.desktop_command(True,"darwin")[-1], "--disable-gpu")
        self.assertNotIn("--ozone-platform=x11", client.desktop_command(True,"darwin"))

    def test_native_platform_data_paths(self):
        home = Path("/example/home")
        self.assertEqual(client.g.data_dir("darwin", home),home/"Library/Application Support/infinitary-kiro-client")
        self.assertEqual(client.g.data_dir("linux", home),home/".local/share/infinitary-kiro-client")

    def test_setup_help(self):
        result=subprocess.run(["bash", str(client.ROOT/"setup.sh"),"--help"], text=True,capture_output=True,check=True)
        self.assertIn("--no-start",result.stdout)

    def test_safe_display_launch(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(client.g, "STATE", Path(tmp)), \
             patch.object(client.sys, "platform", "linux"), patch.object(client.sp, "Popen") as pop, \
             patch.object(client.time, "sleep"), patch.object(client, "catalogue", return_value=2), \
             patch.object(client.g, "command") as cmd:
            pop.return_value.poll.side_effect = [None, 0]
            client.launch({}, True)
            self.assertEqual(cmd.call_args.args, ("node", "scripts/dev.ts", "--", "--ozone-platform=x11", "--disable-gpu"))
            self.assertEqual(cmd.call_args.kwargs["env"]["INFINITARY_USER_DATA_DIR"], str(Path(tmp)/"desktop"))

    @unittest.skipIf(os.geteuid() == 0, "setup intentionally refuses root")
    def test_guided_setup_with_installed_tools(self):
        # A pseudo-terminal exercises the actual confirmation + account check.
        # Fake already-installed tools mean no network and no real login.
        with tempfile.TemporaryDirectory(prefix="Kiro setup ") as tmp:
            root = Path(tmp)
            app = root/"app"
            target = app/"integrations/kiro"
            home = root/"home"
            bins = home/".local/bin"
            bins.mkdir(parents=True)
            shutil.copytree(client.ROOT, target, ignore=shutil.ignore_patterns("__pycache__"))
            (app/"package.json").write_text('{"packageManager":"pnpm@12.29.0"}')
            (app/"pnpm-lock.yaml").write_text("fixture")
            scripts = {
                "node": 'case "$*" in *"packageManager"*) echo 12.29.0 ;; esac; exit 0',
                "pnpm": 'echo 12.29.0',
                "kiro-cli": '[ "$1" = whoami ]',
                "uv": 'exit 0',
                "curl": 'echo "UNEXPECTED NETWORK"; exit 99',
            }
            for name, code in scripts.items():
                f=bins/name
                f.write_text("#!/bin/sh\n"+code+"\n")
                f.chmod(0o700)
            env = dict(os.environ, HOME=str(home), PATH=str(bins)+os.pathsep+os.environ["PATH"])
            master, slave = pty.openpty()
            try:
                proc = subprocess.Popen(["bash",str(target/"setup.sh"),"--no-start"], stdin=slave, stdout=slave, stderr=slave,env=env)
                os.close(slave)
                slave = -1
                os.write(master,b"y\n")
                output = bytearray()
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    if select.select([master],[],[],0.1)[0]:
                        try:
                            chunk=os.read(master,4096)
                        except OSError:
                            break
                        if not chunk: break
                        output.extend(chunk)
                    elif proc.poll() is not None: break
                if proc.poll() is None: proc.kill()
                self.assertEqual(proc.wait(timeout=5),0,output.decode(errors="replace"))
                self.assertIn(b"Prerequisites ready",output)
                self.assertNotIn(b"UNEXPECTED NETWORK",output)
            finally:
                if slave>=0:os.close(slave)
                os.close(master)

    def test_missing_kiro_login(self):
        with patch.dict(os.environ, {"DISPLAY":":0"}), patch.object(shutil,"which",return_value="installed"), \
             patch.object(client.g,"command",return_value="24"), patch.object(subprocess,"run") as login:
            login.return_value.returncode=1
            with self.assertRaisesRegex(RuntimeError,"kiro-cli login"):
                client.check()
