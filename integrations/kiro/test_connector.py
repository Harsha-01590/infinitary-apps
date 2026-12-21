import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import kiro


class Tests(unittest.TestCase):
    def test_real_http(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path!="/v1/models" or self.headers.get("Authorization")!="Bearer "+"x"*32:
                    self.send_error(403)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"data":[{"id":"auto"},{"id":"other"}]}')
        with HTTPServer(("127.0.0.1",0),Handler) as srv:
            t=threading.Thread(target=srv.serve_forever,daemon=True)
            t.start()
            try:
                url=f"http://127.0.0.1:{srv.server_port}/v1"
                self.assertEqual(kiro.catalogue(url,"x"*32),["auto","other"])
                with self.assertRaises(kiro.urllib.error.HTTPError):
                    kiro.catalogue(url,"bad")
            finally:
                srv.shutdown()
                t.join()

    def test_profile_and_reuse(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(kiro.os.environ,{"HOME":d,"ARIZE_API_KEY":"dummy"}):
            kit=Path(d)
            (kit/"gatewayctl.py").touch()
            (kit/"runtime").mkdir()
            (kit/"runtime/gateway.json").write_text(json.dumps({"port":8002,"key":"x"*32}))
            self.assertEqual(kiro.settings(kit)[0],"http://127.0.0.1:8002/v1")
            with patch.object(kiro,"catalogue",return_value=["auto"]), patch.object(kiro.subprocess,"Popen") as pop, patch.object(kiro.subprocess,"run") as run:
                kiro.launch(kit,argparse.Namespace(action="app"))
                pop.assert_not_called()
                env=run.call_args.kwargs["env"]
                self.assertNotIn("ARIZE_API_KEY",env)
                self.assertEqual(env["INFINITARY_USER_DATA_DIR"],d+"/.local/share/infinitary-kiro-pilot")
                self.assertEqual(run.call_args.args[0],["pnpm","dev"])

    def test_probes(self):
        with tempfile.TemporaryDirectory() as d, patch.object(kiro.subprocess,"run") as run:
            kit=Path(d)
            (kit/"gatewayctl.py").touch()
            kiro.launch(kit,argparse.Namespace(action="probe",model="test"))
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args.args[0][-3:],["--model","test","--stream"])

if __name__=="__main__":
    unittest.main()
