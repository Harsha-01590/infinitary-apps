import os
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

    def test_missing_kiro_login(self):
        with patch.dict(os.environ, {"DISPLAY":":0"}), patch.object(shutil,"which",return_value="installed"), \
             patch.object(client.g,"command",return_value="24"), patch.object(subprocess,"run") as login:
            login.return_value.returncode=1
            with self.assertRaisesRegex(RuntimeError,"kiro-cli login"):
                client.check()
