"""Images made by a ComfyUI server, on this computer or another one. No key and no cost.

Each kind of job is a workflow in ComfyUI's API format: workflows/edit.json, inpaint.json, outpaint.json and
new.json. A file with the same name in ~/.cvt/comfyui/ is used instead, so you can change the model or the
steps in ComfyUI (Export (API)) and keep your version when this script is updated. The nodes that are
filled in are found by their titles:

    NB Prompt           a text encoder           its text
    NB Image            Load Image               the frame
    NB Mask             Load Image               the mask, white where the picture changes
    NB Reference 1..3   Load Image               the reference pictures
    NB Use reference 1..3                        passed over (its first link is used) without that reference
    NB Size             any number of nodes      width and height
    NB Original         a crop                   x, y, width and height of the picture inside an outpaint
    NB Seed             Random Noise, KSampler   the seed
    NB Output           Preview Image            where the result is read
"""

import json
import math
import os
import random

from ...common import CVT_DIR
from ...imaging import CANVAS_BLACK, grey_png, png_first_channel
from ...prompts import REFERENCE_NOTE_MANY, REFERENCE_NOTE_ONE
from ..base import ImageResult, Provider
from .client import Client, ComfyError

OWN_WORKFLOWS = os.path.join(CVT_DIR, "comfyui")
WORKFLOWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workflows")
DEFAULT_ADDRESS = "http://127.0.0.1:8188"
PIXELS = 1024 * 1024  # FLUX.2 klein is at its best around a megapixel
STEP = 16             # and wants sides that divide by this

EDIT = "Keep everything else in the image exactly the same."
# Tried with several seeds each: "remove the object in the center" sometimes left a smaller one, and asking to
# "match the surrounding light" gave bright patches.
FILL = ("Remove every object, vehicle and person from the middle of the picture. An empty scene: only the ground and "
        "background continue there. " + EDIT)
OUTPAINT = ("Extend this photo past its edges: one continuous photo with the same exposure, light, color and grain. "
            "No visible borders. Keep the original part unchanged.")


def made_size(pixels):
    """(width, height) to work at: about a megapixel, in the shape of `pixels`."""
    width, height = pixels
    scale = math.sqrt(PIXELS / float(width * height))
    return tuple(max(STEP, int(round(side * scale / STEP)) * STEP) for side in (width, height))


def load_workflow(kind):
    for folder in (OWN_WORKFLOWS, WORKFLOWS):
        path = os.path.join(folder, kind + ".json")
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    workflow = json.load(f)
                if not all("class_type" in node and "inputs" in node for node in workflow.values()):
                    raise ValueError("it is not in ComfyUI's API format: use Export (API)")
                return workflow
            except (OSError, ValueError, AttributeError, TypeError) as e:
                raise ComfyError("could not read the workflow %s: %s" % (path, e))
    raise ComfyError("the workflow %s.json is missing" % kind)


def titled(workflow, title):
    """The IDs of the nodes with this title."""
    return [key for key, node in workflow.items()
            if ((node.get("_meta") or {}).get("title") or "").strip().lower() == title.lower()]


def put(workflow, title, required=True, **values):
    """Set inputs on every node with this title (only inputs the node has)."""
    found = titled(workflow, title)
    if required and not found:
        raise ComfyError("the workflow has no node titled \"%s\"" % title)
    for key in found:
        inputs = workflow[key]["inputs"]
        inputs.update({k: v for k, v in values.items() if k in inputs})


def skip_node(workflow, title):
    """Pass over a node: whatever reads it reads its first link instead."""
    for key in titled(workflow, title):
        before = next((v for v in workflow[key]["inputs"].values() if isinstance(v, list)), None)
        for node in workflow.values():
            for name, value in node["inputs"].items():
                if isinstance(value, list) and value[0] == key:
                    node["inputs"][name] = before
        del workflow[key]


def needed(workflow, output):
    """Only the nodes that `output` depends on: ComfyUI also checks the others."""
    keep, todo = set(), [output]
    while todo:
        key = todo.pop()
        if key not in keep and key in workflow:
            keep.add(key)
            todo += [v[0] for v in workflow[key]["inputs"].values() if isinstance(v, list) and v]
    return {key: node for key, node in workflow.items() if key in keep}


def picture_box(frame, mask):
    """Where the picture is inside an outpaint: (left, top, right, bottom, width, height). That is what the
    mask leaves out or, with no mask, what is not black. None when there is nothing to extend."""
    if mask:
        width, height, rows = png_first_channel(mask)
        kept = [(y, row) for y, row in enumerate(rows) if min(row) < 128]
        columns = [min(column) < 128 for column in zip(*rows)]
    else:
        width, height, rows = png_first_channel(frame)
        greens = png_first_channel(frame, 1)[2] if frame[25] in (2, 6) else rows
        rows = [bytearray(map(max, r, g)) for r, g in zip(rows, greens)]
        kept = [(y, row) for y, row in enumerate(rows) if max(row) > CANVAS_BLACK]
        columns = [max(column) > CANVAS_BLACK for column in zip(*rows)]
    if not kept or not any(columns):
        return None
    left, right = columns.index(True), width - columns[::-1].index(True)
    return left, kept[0][0], right, kept[-1][0] + 1, width, height


class ComfyUI(Provider):
    name = "ComfyUI"
    models = [("ComfyUI: FLUX.2 klein 4B (your own computer)", "comfyui-flux2-klein-4b")]
    needs_key = False

    def tags(self, model):
        return "klein", "Klein"

    def sizes(self, model):
        return ["Default", "Exact"]  # Exact is the node's own default; the result is resized to it

    def size_label(self, model, size):
        return ("Default (about 1 megapixel)" if size == "Default" else
                "Exact: about 1 megapixel, resized to the size sent")

    def size_note(self, size, sent):
        if not sent or sent[0] * sent[1] <= 1.5 * PIXELS:
            return ""
        return ("ComfyUI made it at %dx%d and it is resized up to %dx%d; a smaller mask keeps more "
                "detail." % (made_size(sent) + tuple(sent)))

    def new_image_note(self, size, comp_size, returned):
        if not returned or not comp_size or tuple(returned) == tuple(comp_size):
            return ""
        return "It is %dx%d, as generated (the comp is %dx%d)." % (tuple(returned) + tuple(comp_size))

    def prompt(self, typed, kind, wording, masked=False, references=0):
        """Short and about the picture: this model does not see the mask, only what is around it."""
        if kind == "outpaint":
            words = OUTPAINT
        elif kind == "inpaint":
            words = "" if wording != "fill" else EDIT if typed else FILL
        else:
            words = EDIT if kind == "edit" and wording == "fill" else ""
        parts = [typed, words]
        if references:
            first = 1 if kind == "new" else 2  # the mask is not one of the pictures it sees
            numbers = list(range(first, first + references))
            parts.append(REFERENCE_NOTE_ONE % first if references == 1 else
                         REFERENCE_NOTE_MANY % (", ".join(str(n) for n in numbers[:-1]), numbers[-1]))
        return " ".join(p for p in parts if p)

    def address(self):
        from ...settings import load_settings  # settings.py needs the registry, which needs this module
        return load_settings().get("comfyui_address") or DEFAULT_ADDRESS

    def problem(self):
        return Client(self.address()).problem()

    def generate(self, key, request, tick=None):
        try:
            client = Client(self.address())
            workflow, output = self.fill_in(client, request)
            pictures = client.run(workflow, output, tick)
        except ComfyError as e:
            return ImageResult(error=str(e))
        if pictures is None:
            return ImageResult(error="cancelled")
        return ImageResult(pictures, no_image="" if pictures else "ComfyUI finished without a picture")

    def finished(self):
        from ...settings import load_settings
        if load_settings().get("comfyui_free_memory", True):
            try:
                Client(self.address()).free()
            except ComfyError:  # the images say so already when it has stopped
                pass

    def fill_in(self, client, request):
        """The workflow for a request, with its pictures sent: (workflow, ID of the output node)."""
        workflow = load_workflow(request.kind)
        width, height = made_size(request.pixels or (1024, 1024))
        put(workflow, "NB Prompt", text=request.prompt)
        put(workflow, "NB Size", required=False, width=width, height=height)
        seed = random.getrandbits(48)
        put(workflow, "NB Seed", noise_seed=seed, seed=seed)
        mask = request.masks[0][0] if request.masks else None
        if request.kind == "outpaint":
            frame, mime = request.frame
            if not mask and mime != "image/png":
                raise ComfyError("the frame is too large to find its black areas: use a mask, or a smaller frame")
            box = picture_box(frame, mask)
            if not box or box[:4] == (0, 0) + box[4:]:
                raise ComfyError("no black areas were found around the picture, so there is nothing to extend")
            left, top, right, bottom, w, h = box
            if not mask:
                edge, middle = bytes([255]) * w, (bytes([255]) * left + bytes(right - left) + bytes([255]) * (w - right))
                mask = grey_png(w, h, [middle if top <= y < bottom else edge for y in range(h)])
            sx, sy = width / float(w), height / float(h)
            x, y = int(round(left * sx)), int(round(top * sy))
            put(workflow, "NB Original", x=x, y=y, width=max(STEP, int(round(right * sx)) - x),
                height=max(STEP, int(round(bottom * sy)) - y))
        for n in range(1, 4):
            if n <= len(request.references):
                put(workflow, "NB Reference %d" % n, image=client.upload(*request.references[n - 1]))
            else:
                skip_node(workflow, "NB Use reference %d" % n)
        if request.frame:
            put(workflow, "NB Image", image=client.upload(*request.frame))
        if mask:
            put(workflow, "NB Mask", image=client.upload(mask, "image/png"))
        output = titled(workflow, "NB Output")
        if not output:
            raise ComfyError("the workflow has no node titled \"NB Output\"")
        return needed(workflow, output[0]), output[0]
