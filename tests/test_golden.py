"""Compares what the code does with golden.json: the pure helpers' results, and for each kind of job the
request that would be sent, the nodes added to the comp and the message shown.

Run:                  python -m unittest discover tests
After a wanted change: set UPDATE_GOLDEN=1, run it again, and read the diff of golden.json."""
import base64
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_fusion as fake  # noqa: E402
from support import ROOT, nb, patch, set_resolve  # noqa: E402
from cvt_nano_banana.providers import registry as provider_registry  # noqa: E402

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden.json")
UPDATE = bool(os.environ.get("UPDATE_GOLDEN"))
NB2, NB3 = "gemini-3.1-flash-image", "gemini-nano-banana-3"
PLATE = (800, 600, (120, 110, 100, 255), [(300, 200, 380, 290, (200, 30, 30, 255))])
MASK_BOX = (290, 190, 390, 300, (255, 255, 255, 255))


def tidy(value, folder=""):
    """As JSON keeps it, with the temporary folder and this system's slashes taken out."""
    def walk(v):
        if isinstance(v, str):
            v = v.replace("\\", "/")
            return v.replace(folder.replace("\\", "/"), "<OUT>") if folder else v
        if isinstance(v, dict):
            return {str(k): walk(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [walk(x) for x in v]
        return v
    return json.loads(json.dumps(walk(value)))


def describe(data):
    """A picture's size and a fingerprint of its pixels (not of the compressed bytes)."""
    at = data.find(b"\x89PNG")
    width, height = struct.unpack(">II", data[at + 16:at + 24])
    pos, packed = at + 8, b""
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        packed += data[pos + 8:pos + 8 + length] if kind == b"IDAT" else b""
        pos += 12 + length
    return "%dx%d %s" % (width, height, hashlib.sha1(zlib.decompress(packed)).hexdigest()[:12])


class GoldenCase(unittest.TestCase):
    maxDiff = None

    def check(self, name, value, folder=""):
        value = tidy(value, folder)
        golden = {}
        if os.path.exists(GOLDEN):
            with open(GOLDEN, encoding="utf-8") as f:
                golden = json.load(f)
        if UPDATE:
            golden[name] = value
            with open(GOLDEN, "w", encoding="utf-8", newline="\n") as f:
                json.dump(golden, f, indent=1, sort_keys=True)
                f.write("\n")
            return
        self.assertIn(name, golden)
        self.assertEqual(golden[name], value)


class Helpers(GoldenCase):
    def test_sizes(self):
        sizes = [(1920, 1080), (410, 511), (3840, 3870), (2048, 1152), (100, 4000), (0, 5)]
        self.check("sizes", {
            "exact": [nb.exact_size(s) for s in sizes],
            "note": [nb.exact_note("Exact", s) for s in sizes],
            "request": [nb.request_size(k, (1920, 1080)) for k in ("Default", "Exact", "2K", "", None)],
            "request_unknown": nb.request_size("Exact", None),
            "aspect": [nb.nearest_aspect(s) for s in sizes[:-1]] + [nb.nearest_aspect((5, 0))],
            "labels": {m: [nb.size_label(m, s) for s in nb.model_sizes(m)] for _, m in nb.MODELS},
            "tags": {m: nb.model_tags(m) for m in [m for _, m in nb.MODELS] + ["other"]},
            "models": nb.MODELS,
            "new": [nb.new_image_note("Exact", (3840, 2160), (2048, 1152)), nb.new_image_note("1K", (9, 9), (9, 9))]})

    def test_crops(self):
        boxes = [(10, 10, 40, 40), (300, 200, 900, 700), (0, 0, 1920, 1080), (1900, 1060, 1920, 1080)]
        self.check("crops", [nb.crop_box(1920, 1080, b, pad=p) for b in boxes for p in (0.0, 0.35, 2.0)])
        self.assertIsNone(nb.mask_bounds(4, 2, [bytearray(4)] * 2))
        self.assertEqual(nb.mask_bounds(4, 2, [bytearray(4), bytearray([0, 9, 200, 0])]), (1, 1, 3, 2))

    def test_names(self):
        self.check("names", {
            "stem": [nb.name_stem(*n) for n in (("NYC", "sh010"), ("NYC", "NYC_sh010"), ("", "a b/c"),
                                               ("P" * 50, "c" * 60), ("NYC", "NYCB"))],
            "base": [nb.file_base("NYC_sh010", "nb3", "inpaint", 7), nb.file_base("sh", "nb2", "new")]})

    def test_letters(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        for name in ("x_A.png", "x_C_cutout1_vase.png", "x_b.png", "xy_B.png"):
            open(os.path.join(folder, name), "w").close()
        self.assertEqual(nb.next_letters(folder, "x", 3), ["B", "D", "E"])
        self.assertEqual(nb.next_letters(folder, "new", 28)[-3:], ["Z", "AA", "AB"])

    def test_layers(self):
        plans = [nb.plan_layer_boxes(["the desk chair.", "", "iMac 24"], [2, 5]), nb.plan_layer_boxes([""], []),
                 nb.plan_layer_boxes(["x"] * 9, []),
                 nb.plan_layers("- a vase\n\nmask 2: the lamp\n3. plant", [1, 2]), nb.plan_layers("mask 4", [1]),
                 nb.plan_layers("mask 1\nmask 1", [1])]
        items = plans[0][0]
        self.check("layers", {
            "plans": plans, "names": nb.layer_names(items), "comments": nb.layer_comments(items, " sky "),
            "prompts": [nb.layers_prompt(items, [2, 5], shadows, back)
                        for shadows in (False, True) for back in ("", "a beach.\nat dusk")],
            "one_mask": nb.layers_prompt([{"text": "", "mask": 1}], [1])})

    def test_requests(self):
        self.check("requests", [nb.build_request_body("p", None, None, None),
                                nb.build_request_body("p", b"abc", "image/png", "2K", "16:9", [(b"d", "image/jpeg")])])

    def test_replies(self):
        image = {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(b"one").decode()}}
        other = {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b"two").decode()}}

        def reply(*parts, **more):
            return {"candidates": [dict({"content": {"parts": list(parts)}}, **more)]}

        replies = [None, {"error": {"message": "no"}}, {"error": "bad"}, {}, {"promptFeedback": {"blockReason": "S"}},
                   reply({"text": " hi "}), reply(finishReason="SAFETY"), reply({"text": "note"}, image, other)]
        self.check("replies", [[repr(nb.extract_result(r)), repr(nb.extract_images(r))] for r in replies])
        self.assertEqual(len(nb.extract_images(replies[-1])[0]), 2)

    def test_png(self):
        data = fake.png(3, 2, [[(1, 2, 3, 4)] * 3, [(5, 6, 7, 8)] * 3], alpha=True)
        self.assertEqual(nb.png_first_channel(data, 2), (3, 2, [bytearray([3] * 3), bytearray([7] * 3)]))
        self.assertTrue(nb.png_has_alpha(data))
        self.assertEqual(nb.image_size(data), (3, 2))
        for bad, channel in ((b"nope", 0), (data, 4)):
            with self.assertRaises(ValueError):
                nb.png_first_channel(bad, channel)

    def test_paths(self):
        for path in ("C:\\a", "C:/a", "\\\\server\\share", "/Volumes/a"):
            self.assertFalse(nb.unmapped(path), path)
        for path in ("ProjectMedia:/a", "comp:/a", "C:\\%{x}\\a"):
            self.assertTrue(nb.unmapped(path), path)


class Jobs(GoldenCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.comp = fake.Comp(self.folder)
        self.resolve, self.sent, self.failing = None, [], set()
        patch(self, "load_api_key", lambda typed="": "test-key")
        patch(self, "dismiss_render_dialog", lambda *a, **k: (False, ""))
        patch(self, "call_gemini", self.answer)
        self.plate = self.comp.add("MediaIn", "Plate", 10, 5, PLATE)
        self.saver = self.comp.add("Saver", "UserSaver", 14, 5)

    def answer(self, model, key, body, tick=None):
        parts = body["contents"][0]["parts"]
        pictures = [base64.b64decode(p["inline_data"]["data"]) for p in parts if "inline_data" in p]
        self.sent.append({"model": model, "config": body["generationConfig"], "text": parts[0]["text"],
                          "images": [[p["inline_data"]["mime_type"] for p in parts if "inline_data" in p][n] + " "
                                     + describe(d) for n, d in enumerate(pictures)]})
        if tick:
            tick()
        if len(self.sent) in self.failing:
            return None, "the request failed: test"
        layers = "separate raster layers" in parts[0]["text"]
        count = int(parts[0]["text"].split("into ")[1].split()[0]) if layers else 1
        images = [fake.flat_png(64, 48, (n, 9, 9, 128), alpha=n > 0) for n in range(count)]
        return {"candidates": [{"content": {"parts": [{"text": "Here you go."}] + [
            {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(i).decode()}} for i in images]}}]}, ""

    def fusion(self):
        if self.resolve:
            set_resolve(self, self.resolve)
        return fake.Fusion(self.comp, self.resolve)

    def values(self, **more):
        values = nb.default_settings()
        values.update({"key": "", "model": NB3, "output_dir": "comp:/out/"}, **more)
        return values

    def record(self, name, result, extra=None):
        self.assertEqual((self.comp.locks, self.comp.undo), (0, 0))
        self.assertFalse(self.saver.pass_through)
        self.assertEqual(self.comp.attrs["COMPN_RenderStart"], 1001)
        nodes = [{"name": t.Name, "type": t.kind, "at": t.pos, "inputs": t.inputs,
                  "wires": {k: w.Name for k, w in t.wires.items()}}
                 for t in self.comp.tools if t not in (self.plate, self.saver)]
        files = sorted(os.path.relpath(os.path.join(d, f), self.folder) for d, _, fs in os.walk(self.folder)
                       for f in fs)
        self.check(name, {"result": result, "sent": self.sent, "nodes": nodes, "files": files, "extra": extra},
                   self.folder)

    def finish(self, job):
        """Run a job to its end, as the windows do. Returns its (ok, message)."""
        try:
            provider, key, request, count = next(job)
            job.send([provider.generate(key, request) for _ in range(count)])
        except StopIteration as stop:
            return stop.value
        self.fail("the job did not end")

    # --- the script window's jobs ---

    def window(self, name, selected, **values):
        self.comp.select(*selected)
        chosen = self.values(**values)
        result = self.finish(nb.edit_current_frame(self.fusion(), self.comp, chosen, lambda f, t: None))
        self.record("window " + name, result, chosen.get("_attention"))

    def mask(self, name="Polygon1", box=MASK_BOX):
        return self.comp.add("PolygonMask", name, 12, 7, (800, 600, (0, 0, 0, 0), [box]))

    def test_window_edit(self):
        self.window("edit", [self.plate], prompt="make it blue", variations="2", model=NB2, size="2K")

    def test_window_prompt_only_from_crop(self):
        crop = self.comp.add("Crop", "Crop1", 11, 5)
        crop.inputs.update(XSize=400, YSize=300, XOffset=100, YOffset=50, KeepCentered=0)
        crop.ConnectInput("Input", self.plate)
        self.window("crop", [crop], prompt="make it blue", wording="none")

    def test_window_mask(self):
        self.window("mask", [self.plate, self.mask()])

    def test_window_mask_prompt_only(self):
        self.window("mask prompt", [self.plate, self.mask()], prompt="a red ball", wording="none", size="Exact")

    def test_window_outpaint(self):
        self.window("outpaint", [self.plate])

    def test_window_new(self):
        self.window("new", [], mode="new", prompt="a cat", variations="2", size="Exact")

    def test_window_layers(self):
        self.window("layers", [self.plate, self.mask()], wording="layers", shadows=True, plate_pixels=True,
                    layers=["the ball", "a lamp"], background="a beach")

    def test_window_one_fails(self):
        self.failing = {1}
        self.window("one fails", [self.plate], prompt="x", variations="2")

    def test_window_in_resolve(self):
        self.resolve = fake.Resolve()
        self.window("resolve", [self.plate], prompt="x", output_dir=nb.DEFAULT_OUT_DIR)
        clips = self.resolve.root.folders[0].folders[0].folders[0].clips
        self.assertEqual([c.properties["IDT"] for c in clips], ["Inverse sRGB Piecewise"])

    def test_window_refusals(self):
        self.comp.select()
        fusion = self.fusion()
        self.check("window refusals", [
            self.finish(nb.edit_current_frame(fusion, self.comp, self.values(**v), lambda f, t: None)) for v in (
                {"mode": "new"}, {"wording": "none"}, {"prompt": "x"}, {"wording": "layers"},
                {"wording": "layers", "model": NB2})], self.folder)

    # --- the node's jobs ---

    def node(self, name, source=None, refs=(), masks=(), **controls):
        parts = {}
        node = self.comp.add("GroupOperator", "NanoBanana1", 10, 9)
        for part in ("NB_Out", "NB_In", "NB_Ref1", "NB_Ref2", "NB_Ref3", "NB_Loader", "NB_Resize", "NB_Uncrop",
                     "NB_Alpha", "NB_Mask1", "NB_Mask2", "NB_Mask3", "NB_Mask4"):
            tool = fake.Tool(self.comp, "Part", part)
            node.children.append(tool)
        parts, missing = nb.node_parts(node)
        self.assertEqual(missing, [])
        if source is not None:
            parts["NB_In"].ConnectInput("Input", source)
        for n, ref in enumerate(refs, 1):
            parts["NB_Ref%d" % n].ConnectInput("Input", ref)
        for n, mask in enumerate(masks, 1):
            parts["NB_Mask%d" % n].ConnectInput("Input", mask)
        parts["NB_Alpha"].inputs.update({"NBModel": 4, "NBPrompt": "", "NBRoom": 35}, **controls)
        fusion = self.fusion()
        settings = self.values()
        values = nb.node_values(parts, settings)
        job = nb.node_generate(fusion, self.comp, node, parts, values, lambda f, t: None, lambda: False)
        result = self.finish(job)
        self.record("node " + name, result, {"takes": nb.read_takes(node), "parts": {
            k: t.inputs for k, t in parts.items() if t.inputs}})

    def with_alpha(self, boxes=(), alpha=0):
        base = (120, 110, 100, alpha)
        return self.comp.add("MatteControl", "Masked", 10, 7, (800, 600, base, list(boxes)))

    def test_node_edit(self):
        self.node("edit", self.plate, NBPrompt="make it blue", NBVariations=1, NBModel=0, NBSize=4)

    def test_node_inpaint(self):
        self.node("inpaint", self.with_alpha([MASK_BOX[:4] + ((200, 30, 30, 255),)]))

    def test_node_outpaint(self):
        self.node("outpaint", self.with_alpha([(600, 0, 800, 600, (0, 0, 0, 255))]), NBPrompt="more sky", NBRoom=10)

    def test_node_references(self):
        big = self.comp.add("Loader", "Big", 1, 1, (3000, 1500, (1, 2, 3, 255), []))
        self.node("references", self.with_alpha([MASK_BOX]), refs=[self.plate, big], NBPrompt="like image 3")

    def klein(self, problem=""):
        def generate(provider, key, request, tick=None):
            self.sent.append({"model": request.model, "kind": request.kind, "text": request.prompt, "pixels":
                              request.pixels, "images": [m + " " + describe(d) for d, m in request.pictures()]})
            return nb.ImageResult(error="no model") if self.failing else nb.ImageResult(
                [(fake.flat_png(1024, 1024, (1, 2, 3, 255)), "image/png")])
        for name, value in (("generate", generate), ("problem", lambda provider: problem)):
            self.addCleanup(setattr, nb.ComfyUI, name, getattr(nb.ComfyUI, name))
            setattr(nb.ComfyUI, name, value)
        patch(self, "load_api_key", lambda typed="": "")  # it needs none

    def test_node_comfyui(self):
        self.klein()
        self.node("comfyui", self.with_alpha([MASK_BOX]), NBModel=5, NBSize=1)

    def test_node_comfyui_fails(self):
        self.klein()
        self.failing = {1}
        self.node("comfyui fails", self.plate, NBModel=5, NBPrompt="x", NBVariations=2)

    def test_node_comfyui_not_running(self):
        self.klein("ComfyUI is not answering")
        renders = []
        patch(self, "render_alpha_masked", lambda *a, **k: renders.append(1))
        self.node("comfyui not running", self.plate, NBModel=5, NBPrompt="x")
        self.assertEqual((renders, self.sent), ([], []))

    def test_node_comfyui_layers(self):
        self.klein("ComfyUI is not answering")
        self.node("comfyui layers", self.plate, NBModel=5, NBWording=2, NBPrompt="x")
        self.assertEqual(self.sent, [])

    def test_window_comfyui(self):
        self.klein()
        self.window("comfyui", [self.plate, self.mask()], model="comfyui-flux2-klein-4b")

    def test_node_lists_match(self):
        """The macro's lists are fixed text and the node saves a place in them."""
        with open(glob.glob(os.path.join(ROOT, "Macros", "cvt_NanoBanana_v*.setting"))[0], encoding="utf-8") as f:
            macro = f.read()

        def choices(control):
            part = macro[macro.index("\t%s = {\n" % control):]
            return re.findall(r'CCS_AddString = "([^"]*)"', part[:part.index("LINKS_Name")])

        models = provider_registry.MODELS
        self.assertEqual(choices("NBModel"), [label.split(" (")[0] for label, _ in models])
        self.assertEqual(choices("NBSize"), nb.SIZES)
        default = [m for _, m in models].index(provider_registry.DEFAULT_MODEL)
        self.assertEqual(re.findall(r"NBModel = Input { Value = (\d+)", macro), [str(default)])
        self.assertEqual(re.findall(r'Source = "NBModel", Default = (\d+)', macro), [str(default)])

    def test_node_new(self):
        self.node("new", NBPrompt="a cat", NBVariations=2)

    def test_node_layers(self):
        matte = self.comp.add("Loader", "Matte", 1, 1, (400, 300, (0, 0, 0, 255), [(50, 50, 90, 90, fake.WHITE)]))
        self.node("layers", self.plate, masks=[self.mask(), matte], NBWording=2, NBLayerCount=3,
                  NBLayer1="the ball", NBLayer3="a lamp", NBPlate=1, NBVariations=1)

    def test_node_refusals(self):
        for name, source, controls in (("no prompt", None, {}), ("no mask", self.plate, {}),
                                       ("size", self.plate, {"NBModel": 0, "NBSize": 6}),
                                       ("empty alpha", self.with_alpha(), {})):
            self.comp.tools = [t for t in self.comp.tools if t.Name != "NanoBanana1"]
            self.node("refuses " + name, source, **controls)

    def test_node_steps_through_takes(self):
        self.node("before stepping", NBPrompt="a cat", NBVariations=1)
        node = self.comp.FindTool("NanoBanana1")
        for action, wanted in (("next", 1), ("next", 0), ("previous", 1)):
            self.assertEqual(nb.run_node(self.fusion(), self.comp, None, "%s|NanoBanana1" % action), 0)
            self.assertEqual(node.GetData(nb.TAKE_KEY), wanted)


if __name__ == "__main__":
    unittest.main()
