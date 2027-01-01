#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# cvt_nano_banana_v3.36
#
# From Creative Video Tips (CVT)
# Created by Chadwick  |  https://creativevideotips.com
#
# Copyright (c) 2026 Creative Video Tips. Released under the MIT License:
# you may use, copy, change and share it, also commercially, as long as
# this notice and the licence text (LICENSE) stay with it. It comes with
# no warranty.
#
# What it does:
#   1. Renders the output of the selected node at the current frame of the
#      Fusion page (DaVinci Resolve or Fusion Studio) as a still image. When a
#      mask node is selected too, it crops around the mask and sends the mask
#      with the frame, so the model changes only the masked area.
#   2. Sends that frame and your text prompt to ComfyUI on your own computer, or
#      to a Nano Banana (Gemini image) model, to edit it. In the "New image from the prompt" mode it sends only
#      the prompt and gets a brand new image.
#   3. Saves the image into ProjectMedia:/VFX/Nano Banana/ (by default) with the
#      frame number in its name, and adds a Loader for it to the comp (with a
#      mask: Resize, Uncrop and a Merge over the plate through the mask).
#   4. Runs the Nano Banana node (macro cvt_NanoBanana_v3.36.setting) when its
#      Generate, Previous or Next button is clicked: the node's Image input
#      carries the mask in its alpha, up to three Reference inputs go with it,
#      and the result comes out of the node uncropped to the full frame, with
#      your mask in its alpha and no Merge, ready for tracking and relighting.
#   5. In Resolve, also puts every image in the media pool, in VFX > Nano Banana.
#   6. In the Layers mode, splits the frame into a filled-in background and one
#      layer with transparency for each item you describe or mask, and stacks them
#      in the comp with Merges (Nano Banana 3 only).
#
# Version history: CHANGELOG.md in the repository.
#
# Install location: Fusion/Scripts/Comp  (DaVinci Resolve and Fusion Studio; run via
#                   Workspace > Scripts, or with Shift+Alt+G from the hotkey file
#                   of the same version)
# ---------------------------------------------------------------------------
"""
cvt_nano_banana_v3.36.py
===================================

Edit a frame of your Fusion comp with ComfyUI or a Nano Banana (Gemini) image model (optionally only
inside a mask), or make a new image from a prompt, and bring the result into the comp as a
Loader. Called Nano Banana Edit Frame before v3.00.

With ComfyUI you need no key, but it must be running (README.md says how to set it up).
For the Nano Banana models you need a Gemini API key (https://aistudio.google.com/apikey). Paste it into
the window once: it is kept in your macOS Keychain or Windows Credential Manager (encrypted
by your login), never inside the script or in a file. The GEMINI_API_KEY environment variable works too.
Each Gemini request is billed to your Google account, so the script only sends
something when you click Generate.

Notes:
  * Run it from the Fusion page of DaVinci Resolve or from Fusion Studio. Click the
    node whose output you want to edit, put the playhead on the frame, then run the
    script (Workspace > Scripts, or Shift+Alt+G). A temporary Saver is
    added to render that frame and removed again; any other Savers in the comp
    are switched off for that one render and switched back on afterwards.
  * Masks: select the plate node and a mask node (click the plate last, or select any node
    whose type ends in Mask). The script crops around the mask (with room around it, in a shape
    Gemini makes), sends the crop and the mask as a second image, and adds a Resize, an Uncrop
    and a Merge over the plate through your mask after each Loader. Draw the mask on the plate
    (not on a Crop) and include the object's shadow.
  * The Nano Banana node (macro cvt_NanoBanana, Effects > Macros) runs this script from its
    Generate, Previous Take and Next Take buttons. Its Image input carries the mask in its alpha
    (straight, not premultiplied); Reference 1-3 are sent as reference images. The node's output is
    the result uncropped to the full frame with that mask in its alpha; it never merges. The key and
    the Save to folder are the ones this window saves.
  * Mode "Layers": each Cutout box is one layer, back to front, however long its text is. Cutout 1
    goes with mask 1, Cutout 2 with mask 2 and so on; a mask with an empty box is a layer too. The
    Background box may stay empty: the background is then filled in with what would be behind the
    items. With text it is a new background, matched to the items' light and camera. The files are named
    <project>_<clip>_<model>_f<frame>_layers_<letter>_background, ..._cutout1_<item> and so on.
  * In Resolve the images also go into the media pool, in VFX > Nano Banana (inside the FINISHING
    bin when the project has one), so an editor can browse them. The comp uses its own Loaders.
  * Mode "New image from the prompt" sends no frame: the model makes a new image from the prompt,
    in the comp's shape, and it comes back as a Loader, at the size it was generated.
  * If the Saver render does not write a frame, nothing is sent and the status
    line says why. The frame is always the node's output at the current frame of the
    Fusion page, never the timeline frame.
  * In Fusion Studio the folder is comp:/Nano Banana/ (next to the saved comp) and
    the files are named after the composition. Save the comp once first.
  * Files are named <project>_<clip>_<model>_f<frame>_<kind>_<letter>, for example
    NYC_sh010_nb3_f1045_inpaint_A (kind: edit, inpaint or outpaint; a new image is
    <project>_<clip>_<model>_new_<letter>). Fusion Studio has no project name. The letters A, B, C ... carry on from the letters already in
    the folder, so every frame and every try is kept, and a name never ends in digits (Fusion
    would read it as an image sequence). The folder can be a Resolve path name such as
    ProjectMedia:/VFX/Nano Banana/, which follows the open project.
  * A progress bar shows while the image is made (usually 10 to 60
    seconds). The status line updates when the request finishes.
  * To Gemini the image is sent with curl on a Mac (it ships with macOS) and with Python's own urllib on
    Windows, so nothing extra has to be installed.
  * The edited image can come back at a different size from the timeline;
    the aspect ratio normally matches the frame you sent.
"""

import os
import sys

VERSION = "3.36"  # the package's version must be the same


def find_package():
    """Put the folder that holds the cvt_nano_banana package on Python's path. It is Modules/Python in the
    Fusion folder: not in Scripts, where every file would show up in the menu."""
    app = globals().get("fusion") or globals().get("fu")
    folders = []
    if app is not None:
        found = app.MapPathSegments("UserPaths:Modules/Python/") or []
        folders += list(found.values()) if isinstance(found, dict) else list(found)
    if globals().get("__file__"):  # run from a copy of the repository
        up = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        folders.append(os.path.join(up, "Modules", "Python"))
    for folder in folders:
        if os.path.isfile(os.path.join(folder, "cvt_nano_banana", "app.py")):
            sys.path.insert(0, folder)
            return True
    print("Nano Banana: the cvt_nano_banana folder is not in Fusion's Modules/Python folder. Install it again.")
    return False


def start():
    if not find_package():
        return
    from cvt_nano_banana import app, common
    if common.VERSION != VERSION:
        print("Nano Banana: this script is v%s but the cvt_nano_banana folder is v%s. Install both again."
              % (VERSION, common.VERSION))
        return
    given = globals()
    app.main(given.get("resolve"), given.get("fusion"), given.get("comp"), given.get("bmd"))


if __name__ == "__main__" or "resolve" in globals():
    start()
