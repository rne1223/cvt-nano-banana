"""The ComfyUI provider against a small fake server on this computer."""
import http.server
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_fusion as fake  # noqa: E402
from support import nb, patch  # noqa: E402
from cvt_nano_banana.providers import comfyui  # noqa: E402
from cvt_nano_banana.providers.comfyui import client as comfy_client  # noqa: E402

KLEIN = "comfyui-flux2-klein-4b"
RESULT = fake.flat_png(64, 48, (9, 9, 9, 255))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def parse_request(self):
        """ComfyUI is dropping its addresses without /api."""
        if not http.server.BaseHTTPRequestHandler.parse_request(self):
            return False
        if not self.path.startswith("/api/"):
            self.send_error(404)
            return False
        self.path = self.path[4:]
        return True

    def do_GET(self):
        state = self.server.state
        if self.path.startswith("/history/"):
            self.reply({} if state["busy"] else {"job1": state["entry"]})
        elif self.path == "/system_stats":
            self.reply(state["stats"])
        elif self.path == "/queue":
            self.reply({"queue_running": [[0, state["running"], {}, {}, []]], "queue_pending": []})
        elif self.path.startswith("/view?"):
            state["viewed"] = self.path
            self.reply(RESULT)

    def do_POST(self):
        state = self.server.state
        data = self.rfile.read(int(self.headers["Content-Length"]))
        state["posts"].append(self.path)
        if self.path == "/upload/image":
            name = re.search(rb'filename="([^"]+)"', data).group(1).decode()
            state["uploads"][name] = data
            self.reply({"name": name, "subfolder": "nano_banana", "type": "temp"})
        elif self.path == "/prompt":
            state["workflow"] = json.loads(data)["prompt"]
            self.reply(*(state["refuse"] or ({"prompt_id": "job1"}, 200)))
        else:
            state["asked"].append((self.path, json.loads(data)))
            self.reply(b"")


class Provider(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.state = self.server.state = {"busy": False, "running": "job1", "posts": [], "uploads": {}, "asked": [],
                                          "refuse": None, "entry": None, "stats": {"system": {}}}
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = "http://127.0.0.1:%d" % self.server.server_port
        patch(self, "load_settings", lambda: dict(self.more, comfyui_address=self.address))
        self.more = {}
        self.own = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.own)
        patch(self, "OWN_WORKFLOWS", self.own)
        self.provider = nb.provider_for(KLEIN)

    def ask(self, kind, frame=None, masks=(), references=(), pixels=(800, 600), tick=None):
        workflow = comfyui.load_workflow(kind)
        output = comfyui.titled(workflow, "NB Output")[0]
        self.state["entry"] = self.state["entry"] or {"status": {"status_str": "success"}, "outputs": {
            output: {"images": [{"filename": "a b.png", "subfolder": "", "type": "temp"}]}}}
        request = nb.ImageRequest(KLEIN, kind, "do it", frame, masks, references, pixels=pixels)
        return self.provider.generate("", request, tick)

    def node(self, title):
        return [n["inputs"] for n in self.state["workflow"].values() if n["_meta"]["title"] == title]

    def picture(self, colour=(50, 60, 70, 255), boxes=(), size=(80, 60)):
        rows = [[colour] * size[0] for _ in range(size[1])]
        for x0, y0, x1, y1, c in boxes:
            for y in range(y0, y1):
                rows[y][x0:x1] = [c] * (x1 - x0)
        return fake.png(size[0], size[1], rows, alpha=False), "image/png"

    def test_edit(self):
        result = self.ask("edit", self.picture())
        self.assertEqual((result.error, result.no_image, result.images), ("", "", [(RESULT, "image/png")]))
        self.assertEqual(self.node("NB Prompt")[0]["text"], "do it")
        self.assertRegex(self.node("NB Image")[0]["image"], r"^nano_banana/\w{20}\.png \[temp\]$")
        self.assertEqual({(n["width"], n["height"]) for n in self.node("NB Size")}, {(1184, 880)})
        self.assertEqual(len(self.node("NB Size")), 3)
        self.assertEqual(self.node("NB Reference 1"), [])  # not used, so not sent
        self.assertIn("filename=a+b.png", self.state["viewed"])
        for node in self.state["workflow"].values():
            for value in node["inputs"].values():
                self.assertTrue(not isinstance(value, list) or value[0] in self.state["workflow"])

    def test_references(self):
        self.ask("new", references=[self.picture(), self.picture((1, 2, 3, 255))])
        self.assertEqual([len(self.node("NB Reference %d" % n)) for n in (1, 2, 3)], [1, 1, 0])
        self.assertEqual(len(self.state["uploads"]), 2)

    def test_seed_changes(self):
        seeds = set()
        for _ in range(3):
            self.ask("inpaint", self.picture(), [self.picture()])
            seeds.add(self.node("NB Seed")[0]["noise_seed"])
        self.assertEqual(len(seeds), 3)

    def test_outpaint(self):
        black = (0, 0, 0, 255)
        frame = self.picture(boxes=[(0, 0, 20, 60, black), (30, 20, 40, 30, black)])
        mask = self.picture(black, [(0, 0, 20, 60, fake.WHITE)])
        found = []
        for masks in ([mask], []):  # the mask is made from the black areas when there is none
            self.ask("outpaint", frame, masks)
            found.append(self.node("NB Original")[0])
            self.assertEqual(len(self.node("NB Mask")), 1)
        for crop in found:
            self.assertEqual((crop["x"], crop["y"], crop["width"], crop["height"]), (296, 0, 888, 880))
        self.assertIn("nothing to extend", self.ask("outpaint", self.picture()).error)

    def test_made_mask(self):
        rows = [bytes([255, 0]), bytes([0, 7])]
        self.assertEqual(nb.png_first_channel(nb.grey_png(2, 2, rows)), (2, 2, [bytearray(r) for r in rows]))

    def test_cancel_stops_only_our_job(self):
        self.state["busy"] = True
        self.assertEqual(self.ask("new", tick=lambda: False).error, "cancelled")
        self.assertEqual(self.state["asked"], [("/queue", {"delete": ["job1"]}), ("/interrupt", {"prompt_id": "job1"})])
        self.state.update(running="another", asked=[])
        self.ask("new", tick=lambda: False)
        self.assertEqual(self.state["asked"], [("/queue", {"delete": ["job1"]})])

    def test_missing_model(self):
        self.state["refuse"] = ({"error": {"message": "x"}, "node_errors": {"1": {"class_type": "UNETLoader", "errors": [
            {"type": "value_not_in_list", "extra_info": {"received_value": "flux.safetensors"}}]}}}, 400)
        self.assertIn("does not have the model file flux.safetensors", self.ask("new").error)

    def test_missing_node(self):
        self.state["refuse"] = ({"error": {"message": "Node 'X' not found."}, "node_errors": {}}, 400)
        self.assertEqual(self.ask("new").error, "ComfyUI refused the workflow: Node 'X' not found.")
        self.state["refuse"] = (b"<html>", 502)
        self.assertEqual(self.ask("new").error, "ComfyUI answered with HTTP 502")

    def test_stopped_while_running(self):
        for details, text in (({"node_type": "KSampler", "exception_message": "bad\n shape"}, "KSampler node: bad shape"),
                              ({"exception_type": "torch.OutOfMemoryError"}, "ran out of memory")):
            self.state["entry"] = {"status": {"status_str": "error", "messages": [["execution_error", details]]}}
            self.assertIn(text, self.ask("new").error)

    def test_no_picture(self):
        self.state["entry"] = {"status": {"status_str": "success"}, "outputs": {}}
        self.assertTrue(self.ask("new").no_image)

    def test_not_running(self):
        for address in ("127.0.0.1:1", "nonsense://x", "http://["):
            self.address = address
            self.assertIn("ComfyUI is not answering at", self.ask("new").error)

    def test_problem(self):
        self.assertEqual(self.provider.problem(), "")
        self.state["stats"] = {}
        self.assertIn("it is not ComfyUI", self.provider.problem())
        self.state["stats"] = b"<html>"
        self.assertIn("Check the address", self.provider.problem())
        self.address = "127.0.0.1:1"
        self.assertIn("Start it", self.provider.problem())
        with socket.socket() as silent:  # takes the connection and says nothing, as when it is busy
            silent.bind(("127.0.0.1", 0))
            silent.listen(1)
            self.address = "127.0.0.1:%d" % silent.getsockname()[1]
            self.assertEqual(self.provider.problem(), "")

    def test_frees_memory(self):
        self.provider.finished()
        self.assertEqual(self.state["asked"], [("/free", {"unload_models": True, "free_memory": True})])
        self.more = {"comfyui_free_memory": False}
        self.provider.finished()
        self.assertEqual(len(self.state["asked"]), 1)
        self.more, self.address = {}, "127.0.0.1:1"
        self.provider.finished()  # it has stopped: nothing to free, and no error

    def test_stops_answering(self):
        patch(self, "SILENCE", 0.5)
        self.state["busy"] = True

        def tick():
            if self.state["posts"] and self.address:
                self.address = ""
                self.server.shutdown()
                self.server.server_close()

        self.assertIn("ComfyUI is not answering", self.ask("new", tick=tick).error)

    def test_own_workflow(self):
        path = os.path.join(self.own, "new.json")
        workflow = comfyui.load_workflow("new")
        del workflow[comfyui.titled(workflow, "NB Prompt")[0]]
        for content, text in ((json.dumps(workflow), "no node titled \"NB Prompt\""), ("{", "could not read"),
                              ('{"nodes": []}', "Export (API)")):
            with open(path, "w") as f:
                f.write(content)
            with self.assertRaises(comfy_client.ComfyError) as caught:
                self.provider.fill_in(None, nb.ImageRequest(KLEIN, "new", "x", pixels=(10, 10)))
            self.assertIn(text, str(caught.exception))

    def test_wording(self):
        say = self.provider.prompt
        self.assertIn("Remove every object", say("", "inpaint", "fill", True))
        self.assertNotIn("Remove every object", say("a red ball", "inpaint", "fill", True))
        self.assertEqual(say("a red ball", "inpaint", "none", True), "a red ball")
        self.assertIn("Images 2 and 3", say("x", "inpaint", "none", True, 2))
        self.assertEqual(say("a cat", "new", "fill"), "a cat")


if __name__ == "__main__":
    unittest.main()
