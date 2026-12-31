"""Google's Nano Banana (Gemini image) models: what they can do, the request and the reply."""

import base64
import json
import os
import subprocess
import tempfile
import time

from ..common import IS_WINDOWS
from ..platform.keystore import KEY_PATTERN, load_api_key
from ..platform.transport import _post_urllib
from .base import ImageResult, Provider

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
# Google AI Studio's API key page, opened by the key window's Get a Key button (v3.29).
KEY_PAGE_URL = "https://aistudio.google.com/apikey"
MAX_INLINE_BYTES = 14 * 1024 * 1024      # Gemini inline images must stay under about 20 MB in all

# Label shown in the window -> model ID sent to the API.
MODELS = [
    ("Nano Banana 2 (balanced)", "gemini-3.1-flash-image"),
    ("Nano Banana Pro (best quality)", "gemini-3-pro-image"),
    ("Nano Banana 2 Lite (fastest)", "gemini-3.1-flash-lite-image"),
    ("Nano Banana 2.1", "gemini-nano-banana-2.1"),
    ("Nano Banana 3 (newest)", "gemini-nano-banana-3"),
]
# Model ID -> (tag at the start of file names, Loader tag). Names never get a dot or a dash.
MODEL_TAGS = {
    "gemini-3.1-flash-image": ("nb2", "NB2"),
    "gemini-3-pro-image": ("nbpro", "NBPro"),
    "gemini-3.1-flash-lite-image": ("nb2lite", "NB2Lite"),
    "gemini-nano-banana-2.1": ("nb21", "NB21"),
    "gemini-nano-banana-3": ("nb3", "NB3"),
}
# Sizes each model accepts (asked of the API on 2026-12-09; others are refused), smallest first.
# "Exact" sends <width>x<height>: the image comes back at exactly the size sent (Nano Banana 3 only).
MODEL_SIZES = {
    "gemini-3.1-flash-image": ["Default", "512", "1K", "2K", "4K"],
    "gemini-3-pro-image": ["Default", "1K", "2K", "4K"],
    "gemini-3.1-flash-lite-image": ["Default", "1K"],
    "gemini-nano-banana-2.1": ["Default", "512", "1K", "2K", "4K"],
    "gemini-nano-banana-3": ["Default", "Exact", "1K", "2K", "4K", "8K"],
}
SIZES = ["Default", "Exact", "512", "1K", "2K", "4K", "8K"]
# What each size gives for a 16:9 frame (measured; other shapes have about the same pixel count).
SIZE_PIXELS = {"512": "688 x 384", "1K": "1376 x 768", "2K": "2752 x 1536", "4K": "5504 x 3072"}
SIZE_PIXELS_NB3 = {"1K": "1344 x 756", "2K": "2720 x 1530", "4K": "5440 x 3060", "8K": "10880 x 6120"}


def model_tags(model):
    """(file tag, Loader tag) for a model ID."""
    return MODEL_TAGS.get(model, ("nb", "NB"))


def model_sizes(model):
    return MODEL_SIZES.get(model, ["Default", "1K", "2K", "4K"])


def size_label(model, size):
    """The Size list's text for a size, with its pixel size."""
    if size == "Default":
        return "Default (the model chooses, about 1K)"
    if size == "Exact":
        return "Exact: the size sent (comp size for a new image)"
    table = SIZE_PIXELS_NB3 if model == "gemini-nano-banana-3" else SIZE_PIXELS
    return "%s (%s at 16:9)" % (size, table.get(size, "?"))


EXACT_MIN_SIDE = 1024  # Nano Banana 3 refuses an exact size much smaller (410 x 511 was refused,
                       # 1017 x 1271 made); a smaller image is asked for scaled up, then resized back
EXACT_MAX_SIDE = 2048  # and anything over 2048 a side (2049 x 2048 and 3840 x 3870 refused, 2048 x 1152


                       # made); a bigger image is asked for scaled down, then resized back up


def exact_size(sent):
    """(width, height) to ask for with Exact: the size sent, at the same shape scaled up so its short
    side is at least EXACT_MIN_SIDE, or down so its long side is at most EXACT_MAX_SIDE (the long
    side wins when both apply, for very wide or tall images)."""
    w, h = int(sent[0]), int(sent[1])
    if w <= 0 or h <= 0:
        return w, h
    scale = max(1.0, EXACT_MIN_SIDE / float(min(w, h)))
    scale = min(scale, EXACT_MAX_SIDE / float(max(w, h)))
    if scale == 1.0:
        return w, h
    return (max(1, min(EXACT_MAX_SIDE, int(round(w * scale)))),
            max(1, min(EXACT_MAX_SIDE, int(round(h * scale)))))


def exact_note(size, sent):
    """A note for the status when Exact had to ask for a smaller image than the one sent, or ""."""
    if size != "Exact" or not sent:
        return ""
    w, h = exact_size(sent)
    if max(w, h) >= max(int(sent[0]), int(sent[1])):
        return ""
    return ("Nano Banana 3 makes Exact sizes only up to %d pixels a side, so the %dx%d image was asked "
            "for at %dx%d and resized back up; choose 4K or 8K for more detail." % (
                EXACT_MAX_SIDE, int(sent[0]), int(sent[1]), w, h))


def new_image_note(size, comp_size, returned):
    """A note for the status on a new image's size when it is not the comp's, or ""."""
    if not returned or not comp_size or tuple(returned) == tuple(comp_size):
        return ""
    note = "It is %dx%d, as generated (the comp is %dx%d)." % (tuple(returned) + tuple(comp_size))
    if exact_note(size, comp_size):
        note += (" Nano Banana 3 makes Exact sizes only up to %d pixels a side; choose 4K or 8K for a "
                 "bigger image." % EXACT_MAX_SIDE)
    return note


def request_size(size, sent):
    """(imageSize to send or None, True when the aspect ratio must be left out). Exact sends the
    pixel size (scaled up when small, see exact_size), which the API refuses together with an
    aspect ratio."""
    if size == "Exact":
        if sent:
            return "%dx%d" % exact_size(sent), True
        return None, False
    if not size or size == "Default":
        return None, False
    return size, False


# The Layers mode: the model sends back several images when the prompt asks for layers, the filled-in
# background first and then each item as a PNG with transparency. The "exactly as it is" wording
# matters: without it the model redraws the items (it invented a reflection in a screen).
LAYERS_MODEL = "gemini-nano-banana-3"  # the others send flat pictures


def build_request_body(prompt, image_bytes, mime, size, aspect=None, extra_images=()):
    """The JSON for generateContent: the prompt plus the frame to edit (none for a new image) and
    any extra images, such as the mask, given as (bytes, mime)."""
    # PNG: the default, JPEG, keeps color at half resolution. Every model takes this (tested 2026-12-10).
    config = {"responseModalities": ["TEXT", "IMAGE"],
              "responseFormat": {"image": {"mimeType": "IMAGE_PNG"}}}
    image_config = {}
    if size and size != "Default":
        image_config["imageSize"] = size
    if aspect:
        image_config["aspectRatio"] = aspect
    if image_config:
        config["imageConfig"] = image_config
    parts = [{"text": prompt}]
    images = ([(image_bytes, mime)] if image_bytes else []) + list(extra_images)
    for data, kind in images:
        parts.append({"inline_data": {"mime_type": kind,
                                      "data": base64.b64encode(data).decode("ascii")}})
    return {"contents": [{"parts": parts}], "generationConfig": config}


def extract_result(response):
    """Pull the edited image out of a generateContent reply.

    Returns (image_bytes, mime, note, error). The note is any text the model
    sent back; error is a plain-language reason when there is no image."""
    if not isinstance(response, dict):
        return None, None, "", "unexpected reply from Gemini"
    if "error" in response:
        err = response["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return None, None, "", "Gemini returned an error: %s" % msg
    candidates = response.get("candidates") or []
    if not candidates:
        block = (response.get("promptFeedback") or {}).get("blockReason")
        if block:
            return None, None, "", "the prompt or frame was blocked (%s)" % block
        return None, None, "", "Gemini sent no result"
    cand = candidates[0]
    parts = (cand.get("content") or {}).get("parts") or []
    note = " ".join(p["text"].strip() for p in parts if p.get("text")).strip()
    for part in parts:
        data = part.get("inlineData") or part.get("inline_data")
        if data and data.get("data"):
            mime = data.get("mimeType") or data.get("mime_type") or "image/png"
            return base64.b64decode(data["data"]), mime, note, ""
    reason = cand.get("finishReason") or "no image in the reply"
    if note:
        reason = "%s. Gemini said: %s" % (reason, note)
    return None, None, note, reason


def extract_images(response):
    """Every image of a generateContent reply, in order (the Layers mode gets several).

    Returns ([(bytes, mime)], note, error), as extract_result."""
    first, mime, note, error = extract_result(response)
    if error:
        return [], note, error
    images = []
    for part in (response["candidates"][0].get("content") or {}).get("parts") or []:
        data = part.get("inlineData") or part.get("inline_data")
        if data and data.get("data") and not part.get("thought"):
            images.append((base64.b64decode(data["data"]),
                           data.get("mimeType") or data.get("mime_type") or "image/png"))
    return images or [(first, mime)], note, ""


def call_gemini(model, key, body, tick=None):
    """POST the request. Returns (response_dict, error_text).

    tick(), if given, is called about ten times a second while waiting, so the window can repaint."""
    body_path = out_path = None
    if not KEY_PATTERN.match(key or ""):
        return None, ("that API key has characters a Gemini key never has (a space, a quote or a line "
                      "break), so nothing was sent: paste it again")
    if IS_WINDOWS:
        return _post_urllib(API_URL % model, key, body, tick)
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(body, f)
            body_path = f.name
        # The key goes in on stdin as a curl config line, so it never shows in the process list.
        config = 'header = "x-goog-api-key: %s"\n' % key.replace("\\", "\\\\").replace('"', '\\"')
        cmd = ["/usr/bin/curl", "-sS", "--max-time", "360", "-X", "POST", API_URL % model,
               "-H", "Content-Type: application/json", "-K", "-", "--data-binary", "@" + body_path]
        out_f = tempfile.NamedTemporaryFile(delete=False, suffix=".out")
        out_path = out_f.name
        err_f = tempfile.TemporaryFile()
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=out_f, stderr=err_f)
        proc.stdin.write(config.encode("utf-8"))
        proc.stdin.close()
        started = time.time()
        while proc.poll() is None:
            if tick is not None:
                if tick() is False:
                    proc.kill()
                    return None, "cancelled"
            else:
                time.sleep(0.1)
            if time.time() - started > 400:
                proc.kill()
                return None, "the request took too long"
        out_f.close()
        err_f.seek(0)
        stderr_bytes = err_f.read()
        with open(out_path, "rb") as f:
            stdout_bytes = f.read()
        returncode = proc.returncode
    except (OSError, subprocess.SubprocessError) as e:
        return None, "could not run curl: %s" % e
    finally:
        for leftover in (body_path, out_path):
            if leftover:
                try:
                    os.remove(leftover)
                except OSError:
                    pass
    if returncode != 0:
        detail = stderr_bytes.decode("utf-8", "replace").strip() or "curl exit code %d" % returncode
        return None, "the request failed: %s" % detail
    try:
        return json.loads(stdout_bytes.decode("utf-8", "replace")), ""
    except ValueError:
        return None, "Gemini sent a reply that is not JSON"


class Gemini(Provider):
    name = "Gemini"
    models = MODELS
    layers_model = LAYERS_MODEL
    max_bytes = MAX_INLINE_BYTES

    def key(self, typed=""):
        return load_api_key(typed)

    def tags(self, model):
        return model_tags(model)

    def sizes(self, model):
        return model_sizes(model)

    def size_label(self, model, size):
        return size_label(model, size)

    def request_size(self, size, sent):
        return request_size(size, sent)

    def size_note(self, size, sent):
        return exact_note(size, sent)

    def new_image_note(self, size, comp_size, returned):
        return new_image_note(size, comp_size, returned)

    def generate(self, key, request, tick=None):
        data, mime = request.frame or (None, None)
        body = build_request_body(request.prompt, data, mime, request.size, request.aspect,
                                  request.masks + request.references)
        response, error = call_gemini(request.model, key, body, tick)
        if error:
            return ImageResult(error=error)
        images, note, error = extract_images(response)
        return ImageResult(images, note, no_image=error)
