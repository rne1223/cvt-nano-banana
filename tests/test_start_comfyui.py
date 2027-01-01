"""The start-comfyui command, with a small stand-in for ComfyUI."""
import contextlib
import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import ROOT  # noqa: E402
from cvt_nano_banana.providers.comfyui import start  # noqa: E402

PACKAGE = os.path.join(ROOT, "Modules", "Python", "cvt_nano_banana")
SERVER = """import http.server, sys, threading, time
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"system": {}}')
        threading.Thread(target=self.server.shutdown).start()
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever(0.05)
"""


class Start(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.settings = {"comfyui_address": "127.0.0.1:%d" % self.port, "comfyui_folder": ""}
        self.saved = []
        for name, value in (("load_settings", lambda: dict(self.settings)), ("save_settings", self.saved.append)):
            patcher = mock.patch.object(start, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def file(self, *parts, text=""):
        path = os.path.join(self.folder, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = start.start_comfyui(*args)
        return code, out.getvalue()

    def test_find_portable(self):
        root = os.path.join(self.folder, "ComfyUI_windows_portable")
        main = self.file("ComfyUI_windows_portable", "ComfyUI", "main.py")
        self.assertIsNone(start.find_comfyui(self.folder))  # some other main.py
        self.file("ComfyUI_windows_portable", "ComfyUI", "comfy", "x.py")
        self.assertIsNone(start.find_comfyui(self.folder))  # no Python
        python = self.file("ComfyUI_windows_portable", "python_embeded", "python.exe")
        for folder in (self.folder, root, os.path.join(root, "ComfyUI")):
            self.assertEqual(start.find_comfyui(folder), (python, main))

    def test_find_checkout(self):
        main, python = self.file("main.py"), self.file("venv", "bin", "python")
        self.file("comfy", "x.py")
        self.assertEqual(start.find_comfyui(self.folder), (python, main))

    def test_command_line(self):
        line = start.command_line("/c/venv/bin/python", "/c/main.py", "127.0.0.1", 8188, ["--lowvram"])
        self.assertEqual(line[1:], ["-s", "/c/main.py", "--listen", "127.0.0.1", "--port", "8188",
                                    "--disable-auto-launch", "--lowvram"])
        line = start.command_line("/c/python_embeded/python.exe", "m", "127.0.0.1", 1, ["--auto-launch"])
        self.assertEqual(line[-2:], ["--windows-standalone-build", "--auto-launch"])

    def test_starts(self):
        main = self.file("app", "main.py", text=SERVER)
        with mock.patch.object(start, "find_comfyui", lambda folder: (sys.executable, main)):
            code, out = self.run_it(self.folder)
        self.assertEqual(code, 0, out)
        self.assertIn("is ready at http://127.0.0.1:%d" % self.port, out)
        self.assertEqual(self.saved[0]["comfyui_folder"], self.folder)

    def test_ends_early(self):
        main = self.file("app", "main.py", text="raise SystemExit(3)")
        with mock.patch.object(start, "find_comfyui", lambda folder: (sys.executable, main)):
            code, out = self.run_it(self.folder)
        self.assertEqual(code, 3)
        self.assertIn("before it was ready", out)

    def test_not_found(self):
        code, out = self.run_it()
        self.assertEqual((code, self.saved), (1, []))
        self.assertIn("where is ComfyUI?", out)
        code, out = self.run_it(self.folder)
        self.assertEqual((code, self.saved), (1, []))
        self.assertIn("not found in " + self.folder, out)

    def test_address(self):
        for address, words in (("http://192.168.1.5:8188", "not this computer"), ("http://127.0.0.1:x", "not an address")):
            self.settings["comfyui_address"] = address
            code, out = self.run_it(self.folder)
            self.assertEqual(code, 1)
            self.assertIn(words, out)

    def test_answering_already(self):
        with mock.patch.object(start.Client, "_send", lambda *a, **k: b'{"system": {}}'):
            self.assertEqual(self.run_it()[0], 0)
        with mock.patch.object(start.Client, "_send", lambda *a, **k: b"<html>"):
            code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("another program", out)

    def test_run_as_a_folder(self):
        for command, folder in (([PACKAGE], self.folder), (["-m", "cvt_nano_banana"], os.path.dirname(PACKAGE))):
            done = subprocess.run([sys.executable, "-B"] + command + ["start-comfyui", "--help"], cwd=folder,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertIn("--folder", done.stdout)


if __name__ == "__main__":
    unittest.main()
