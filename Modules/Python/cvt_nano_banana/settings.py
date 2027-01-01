"""The remembered settings (an unversioned file, so they carry over between versions). API keys are NOT kept
here: see platform/keystore.py."""

import json
import os

from .common import CVT_DIR, SCRIPT_TITLE
from .prompts import LAYER_BULLET, MAX_LAYERS, OLD_WORDINGS
from .providers.comfyui import DEFAULT_ADDRESS
from .providers.gemini import SIZES
from .providers.registry import DEFAULT_MODEL

SCRIPT_NAME = "nano_banana"   # settings file name, no version in it
OLD_SCRIPT_NAME = "nano_banana_edit_frame"  # the name before v3.00: its settings are read once
VARIATIONS = ["1", "2", "3"]
SETTINGS_PATH = os.path.join(CVT_DIR, SCRIPT_NAME + ".json")
OLD_SETTINGS_PATH = os.path.join(CVT_DIR, OLD_SCRIPT_NAME + ".json")

DEFAULT_OUT_DIR = "ProjectMedia:/VFX/Nano Banana/"
OLD_OUT_DIRS = ("ProjectMedia:/CVT_Nano_Banana/", "ProjectMedia:/CVT_Nano_Banana",
                "ProjectMedia:/VFX/nano_banana/", "ProjectMedia:/VFX/nano_banana",  # v2.04-v2.22
                "comp:/nano_banana/", "comp:/nano_banana",
                "ProjectMedia:/VFX/NanoBanana/"
                "%{resolve:Timeline Name}_%{resolve:Source Name}_%{resolve:Timeline Index}/")


def default_settings():
    return {
        "prompt": "",
        "mode": "edit",
        "model": DEFAULT_MODEL,
        "size": SIZES[0],
        "variations": VARIATIONS[0],
        "add_resize": True,
        "auto_close": True,
        "wording": "fill",
        "plate_pixels": False,
        "shadows": False,
        "layers": [""] * MAX_LAYERS,  # the Cutout boxes
        "background": "",             # the Background box
        "output_dir": DEFAULT_OUT_DIR,
        "comfyui_address": DEFAULT_ADDRESS,
        "comfyui_folder": "",         # where start-comfyui finds it
        "comfyui_free_memory": True,  # after each job, so Resolve has it
    }


def load_settings():
    settings = default_settings()
    path = SETTINGS_PATH if os.path.exists(SETTINGS_PATH) else OLD_SETTINGS_PATH
    try:
        with open(path) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict):
        for key in settings:
            if key in saved:
                settings[key] = saved[key]
        if "wording" not in saved and saved.get("use_template") is False:
            settings["wording"] = "none"  # the old tick, unticked
        settings["wording"] = OLD_WORDINGS.get(settings["wording"], settings["wording"])
        if "layers" not in saved and settings["wording"] == "layers":  # before v3.20: one line for each layer
            lines = [LAYER_BULLET.sub("", line.strip()).strip() for line in settings["prompt"].splitlines()]
            settings["layers"], settings["prompt"] = [line for line in lines if line], ""
    texts = settings["layers"] if isinstance(settings["layers"], list) else []
    settings["layers"] = ([str(t) for t in texts] + [""] * MAX_LAYERS)[:MAX_LAYERS]
    if settings["output_dir"] in OLD_OUT_DIRS:  # an earlier default
        studio = settings["output_dir"].lower().startswith("comp:")
        settings["output_dir"] = OUT_DIR_STUDIO if studio else DEFAULT_OUT_DIR
    return settings


def save_settings(settings):
    try:
        os.makedirs(CVT_DIR, exist_ok=True)
        with open(SETTINGS_PATH, "w") as f:
            json.dump(settings, f, indent=2)
        os.chmod(SETTINGS_PATH, 0o600)  # Resolve runs scripts with umask 000; only you can change it (v3.25)
    except OSError as e:
        print("%s: could not save settings: %s" % (SCRIPT_TITLE, e))


OUT_DIR_RESOLVE = DEFAULT_OUT_DIR
OUT_DIR_STUDIO = "comp:/Nano Banana/"
