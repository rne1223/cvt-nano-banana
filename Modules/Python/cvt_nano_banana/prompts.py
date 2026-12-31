"""The wording sent with a job, the modes, and the plan of the Layers mode."""

import re

# Wording added after the user's text. Each entry: (label in the window, key kept in the settings, text).
OUTPAINT_TEMPLATE = (
    "The image has black areas where the picture has been extended. Fill the black areas with a "
    "natural continuation of the scene, matching the perspective, lighting, colour, texture and "
    "grain of the existing picture. Keep the existing picture exactly the same. Do not add any "
    "new text or marks.")
# Added after the user's text for Mode "Fill mask" when there is a prompt and no mask.
PROMPT_TEMPLATE = (
    "Fill any area you change or remove with what would naturally be behind it, matching the "
    "surrounding texture, lighting, colour and grain. Keep everything else in the image exactly "
    "the same: framing, composition, colours, detail and grain. Do not add any new objects, "
    "text or marks.")
# Sent with a mask (the mask is the second image). The first is for "Fill mask" when the masked
# area has a picture in it (a removal), the second for "Prompt only", and for an outpaint (the
# masked area is black) after OUTPAINT_TEMPLATE.
MASK_TEMPLATE = (
    "Image 2 is a black-and-white mask for image 1. Remove whatever is inside the white area of the "
    "mask from image 1 and fill that area with what would naturally be behind it, matching the "
    "surrounding texture, lighting, color and grain. Keep everything outside the white area exactly "
    "the same. Do not add any new objects, text or marks. Return only the edited image 1.")
MASK_NOTE = (
    "Image 2 is a black-and-white mask for image 1. Make the change only inside the white area of the "
    "mask and keep everything outside it exactly the same. Return only the edited image 1.")
MODES = [
    ("Edit the selected node's frame", "edit"),
    ("New image from the prompt", "new"),
]
WORDINGS = [
    ("Fill mask", "fill", PROMPT_TEMPLATE),
    ("Prompt only", "none", ""),
    ("Layers", "layers", ""),  # one request, several images: see LAYERS_TEMPLATE
]
LAYERS_TEMPLATE = (
    "Split image 1 into %d separate raster layers and return them as %d separate images, in back-to-front "
    "order, each one the full canvas with everything at its original position and scale. "
    "Layer 1: the opaque background, %s "
    "Each following layer: only that item, on a transparent background, cut out of image 1 exactly as it "
    "is: the same pixels, reflections, lighting, color and grain. Do not redraw, clean up or add any detail. "
    "%sItems: %s.")
LAYERS_BACKGROUND_FILL = (
    "with the items below removed and the area behind them, including their shadows and reflections, filled "
    "in with what would naturally be there.")
# The Background box has text, for example for a green screen shot. Nano Banana stands the items in the
# scene first, so the floor, scale and light fit (tested 2026-12-10: better than an empty scene on its own).
LAYERS_BACKGROUND_NEW = (
    "which replaces everything in image 1 that is not one of the items below, such as a green screen, with "
    "this new scene: %s. It fills the whole canvas and none of the items are in it, only the empty scene. "
    "Match the light on the items: the same direction, softness, color and contrast. Match the camera that "
    "filmed the items: the same height, angle, lens and scale. Put the ground where the items would stand "
    "on it.")
# "Keep shadows in layers": the background stays clean, each item brings its own soft shadow.
LAYERS_SHADOW_NOTE = (
    "Below each item also keep the contact shadow it casts on the ground, as soft, semi-transparent black "
    "that fades out to fully transparent: only the darkening, with none of the ground's texture, color or "
    "light in it. The background layer has no shadows of the items. ")
LAYERS_MASK_NOTE = "%s black-and-white mask%s for image 1, used only to point out items; do not return %s."
MAX_LAYERS = 8  # items in one request (the model is made for about 3 to 6 layers)
OLD_WORDINGS = {"remove": "fill", "outpaint": "fill"}  # Object removal and Outpainting, before v3.13

LAYER_MASK_LINE = re.compile(r"^mask\s*(\d+)\b\s*[:.,)=-]*\s*(.*)$", re.IGNORECASE)
LAYER_BULLET = re.compile(r"^(?:[-*\u2022]+|\(?\d{1,2}[.):])\s+")


def check_layers(items):
    if not items:
        return [], ("Say what to cut out, in a Cutout box for each item (Cutout 1 is the one furthest back), or "
                    "connect a mask for each.")
    if len(items) > MAX_LAYERS:
        return [], "That is %d layers; ask for at most %d at a time." % (len(items), MAX_LAYERS)
    return items, ""


def plan_layer_boxes(texts, mask_numbers):
    """The items for the Layers mode, back to front: [{"text", "mask"}] (mask: a mask's number or None),
    and an error. One box is one layer, however long its text is and whatever Returns are in it; box 2
    goes with mask 2. Empty boxes without a mask are skipped; masks past the last box follow, in front."""
    items = []
    for n, text in enumerate(texts, 1):
        text = " ".join((text or "").split()).rstrip(".")
        mask = n if n in mask_numbers else None
        if text or mask:
            items.append({"text": text, "mask": mask})
    items += [{"text": "", "mask": n} for n in mask_numbers if n > len(texts)]
    return check_layers(items)


def plan_layers(prompt, mask_numbers):
    """The same from the one prompt box of a node added before v3.20. Each line is an item; "mask 2: the
    vase" is mask 2, named; masks no line mentions follow, in front of the rest."""
    items, used = [], set()
    for line in (prompt or "").splitlines():
        line = LAYER_BULLET.sub("", line.strip()).strip()
        if not line:
            continue
        match = LAYER_MASK_LINE.match(line)
        if match:
            number = int(match.group(1))
            if number not in mask_numbers:
                return [], "The prompt names mask %d, but there is no mask %d." % (number, number)
            if number in used:
                return [], "The prompt names mask %d twice: give each mask one line." % number
            used.add(number)
            items.append({"text": match.group(2).strip().rstrip("."), "mask": number})
        else:
            items.append({"text": line.rstrip("."), "mask": None})
    items += [{"text": "", "mask": n} for n in mask_numbers if n not in used]
    return check_layers(items)


def layers_prompt(items, mask_numbers, shadows=False, background=""):
    """The text to send. `background`: the new background's description, or "" to fill it in. Image 1 is the frame; the masks follow in the order of `mask_numbers`."""
    wanted = []
    for n, item in enumerate(items, 2):
        text = item["text"]
        if item["mask"] is not None:
            where = "inside the white area of the mask in image %d" % (mask_numbers.index(item["mask"]) + 2)
            text = "%s, which is %s" % (text, where) if text else "the object " + where
        wanted.append("(%d) %s" % (n, text))
    background = " ".join((background or "").split()).rstrip(".")
    prompt = LAYERS_TEMPLATE % (
        len(items) + 1, len(items) + 1,
        LAYERS_BACKGROUND_NEW % background if background else LAYERS_BACKGROUND_FILL,
        LAYERS_SHADOW_NOTE if shadows else "", "; ".join(wanted))
    if mask_numbers:
        last = len(mask_numbers) + 1
        many = last > 2
        prompt += " " + LAYERS_MASK_NOTE % (
            "Images 2 to %d are" % last if many else "Image 2 is a", "s" if many else "",
            "them" if many else "it")
    return prompt


def layer_comments(items, background=""):
    """The text for each layer's Loader Comments, in the order of layer_names: the Background box for the
    background layer, then each cutout's description ("" where nothing was typed). v3.32."""
    return [(background or "").strip()] + [(item.get("text") or "").strip() for item in items]


REFERENCE_NOTE_ONE = ("Image %d is a reference image. Use it only as the prompt describes; do not copy "
                      "its framing.")
REFERENCE_NOTE_MANY = ("Images %s and %d are reference images. Use them only as the prompt describes; do "
                       "not copy their framing.")


def edit_prompt(typed, kind, wording, masked=False, references=0):
    """The typed prompt with the wording that goes with it. `kind` is "new", "edit", "inpaint" or
    "outpaint"; the pictures are numbered as ImageRequest.pictures() orders them."""
    if kind == "new":
        template = ""
    elif masked:
        template = (OUTPAINT_TEMPLATE + "\n\n" + MASK_NOTE if kind == "outpaint" else
                    MASK_TEMPLATE if wording == "fill" and not references else MASK_NOTE)
    elif kind == "outpaint":
        template = OUTPAINT_TEMPLATE
    else:
        template = next((t for _, k, t in WORDINGS if k == wording), "")
    if references:
        first = (kind != "new") + bool(masked) + 1
        numbers = list(range(first, first + references))
        note = (REFERENCE_NOTE_MANY % (", ".join(str(n) for n in numbers[:-1]), numbers[-1])
                if references > 1 else REFERENCE_NOTE_ONE % first)
        template = (template + "\n\n" + note).strip()
    return (typed + "\n\n" + template).strip() if template else typed
