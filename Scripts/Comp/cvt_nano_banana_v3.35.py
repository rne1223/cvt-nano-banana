#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# cvt_nano_banana_v3.35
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
#   2. Sends that frame and your text prompt to a Nano Banana (Gemini image)
#      model to edit it. In the "New image from the prompt" mode it sends only
#      the prompt and gets a brand new image.
#   3. Saves the image into ProjectMedia:/VFX/Nano Banana/ (by default) with the
#      frame number in its name, and adds a Loader for it to the comp (with a
#      mask: Resize, Uncrop and a Merge over the plate through the mask).
#   4. Runs the Nano Banana node (macro cvt_NanoBanana_v3.35.setting) when its
#      Generate, Previous or Next button is clicked: the node's Image input
#      carries the mask in its alpha, up to three Reference inputs go with it,
#      and the result comes out of the node uncropped to the full frame, with
#      your mask in its alpha and no Merge, ready for tracking and relighting.
#   5. In Resolve, also puts every image in the media pool, in VFX > Nano Banana.
#   6. In the Layers mode, splits the frame into a filled-in background and one
#      layer with transparency for each item you describe or mask, and stacks them
#      in the comp with Merges (Nano Banana 3 only).
#
# v2.00: now runs on the Fusion page. It edits the selected node's output at the
#        current frame instead of the timeline frame, saves into a Resolve path
#        name such as ProjectMedia:/VFX/nano_banana/, puts the frame number in
#        the file name, and adds a Loader instead of importing into the media
#        pool.
# v2.01: new Variations choice (1, 2 or 3) in section 2: the same frame and
#        prompt are sent that many times, each result is saved as _v1, _v2 ...
#        and gets its own Loader.
# v2.02: saves like Saver Bake: the folder is now
#        ProjectMedia:/VFX/NanoBanana/<Timeline>_<Source>_<Index>/ (next to
#        VFX/Savers), and the Loader gets a ProjectMedia:/... path so it
#        follows the project. An old saved CVT_Nano_Banana folder is updated.
# v2.03: file names are nb_<source>_f<frame>_<letter>.png (A, B, C ... carry on
#        from the letters already in the folder, so nothing is overwritten and
#        Fusion never reads the names as an image sequence). The Loaders are
#        laid out left to right on a free row below the node and are not
#        connected (no auto Merge), and no file dialog opens. The window shows a
#        progress bar while Gemini works.
# v2.04: the folder is now ProjectMedia:/VFX/nano_banana/ (lowercase with an
#        underscore, like ltx_inpaint_stills) with no sub-folder for each shot.
#        A folder saved by an earlier version is switched to it.
# v2.05: one script for the Fusion page in DaVinci Resolve and for Fusion Studio.
#        In Fusion Studio the images go to comp:/nano_banana/ and are named after
#        the composition (without its _v### tag), as the pre-render scripts do; the
#        comp must have been saved once. The frame sent is always the node's output
#        at the current frame of the Fusion page (the timeline-frame fallback is
#        gone). The Loaders now start to the right of the source node, clear of its
#        wires. A big DONE / NOTHING ADDED status shows when the job ends, with Close.
#        New hotkey file: Shift+Alt+G (now cvt_nano_banana_hotkey_v3.01.fu).
# v2.06: the script clicks OK on Fusion's "Render completed!" box that the frame
#        render leaves on screen, so only this window is left. This needs the
#        app (DaVinci Resolve or Fusion Studio) to be allowed under System
#        Settings > Privacy & Security > Accessibility; without it the box stays
#        and the window says so. The hotkey file is renumbered to match.
# v2.07: each Loader gets two nodes after it (new "Add Resize and Uncrop nodes" tick
#        in section 3): a Resize back to the size of the frame that was sent to
#        Gemini, then, when the selected node was a Crop, a Crop with negative offsets
#        and the size of the original plate that puts the pixels back where they were.
# v2.08: the render range of the Fusion page is put back after the frame render
#        (it was left on the single frame). When the job is done the Close button
#        turns big and teal and Generate is greyed out until you change something,
#        so Generate is not hit again by accident. The search for Fusion's "Render
#        completed!" box is wider (it finds the app by name as well as by process
#        id, and any window with an OK button and that text), and when it still
#        cannot close the box the window lists the windows it saw.
# v2.09: the API key box says "Key saved" when a key is already kept in ~/.cvt, and a
#        key you type is saved when you click Generate (not only after a successful
#        run). Updating the script never asks for the key again.
# v2.10: when the job is done, Generate is drawn grey (it was still teal, as the
#        window's default button) and Close is the teal one. Installed for
#        Fusion Studio too (its own Fusion/Scripts/Comp and Fusion/Config folders).
# v2.11: Fusion Studio fixes. The temporary Saver is added and given its file name with
#        the comp locked, so Studio no longer opens its "Save File" browser for it. The
#        "Render completed!" box is found in Studio too (its window is named with
#        .comp on the end).
# v2.12: the DONE heading is bright orange (and a failure is red). When the job is done
#        Generate and Cancel are hidden and a separate teal Close button, the window's
#        default button, takes their place; Return now closes. Change the prompt or an
#        option and Generate comes back.
# v2.13: the v2.12 button swap did not show (hiding buttons does not work in these
#        windows), so the teal default button itself changes: it says Generate until a
#        run succeeds, then it says Close and closes the window; Cancel is greyed out.
#        Change the prompt or an option and it says Generate again.
# v2.14: new tick under the prompt, "Add the keep-everything-else wording" (on by default):
#        a fixed sentence block is added after your text, telling the model to fill what it
#        removes with what would naturally be behind it, keep everything else identical and
#        add nothing new. Untick it for edits that should change the whole look.
# v2.15: window layout: the new tick no longer covers the bottom of the prompt box (a
#        fixed gap above it), and the window is shorter, with no empty band above the
#        status area.
# v2.16: the Resize and Uncrop nodes sit 3 grid units apart (it was 2), so a Loader with
#        its thumbnail no longer overlaps the Resize below it; positions are also set
#        after the nodes are made, in case Fusion moved them.
# v2.17: the Resize and Uncrop are placed from where the Loader really ended up (Fusion put
#        the Loader about one grid unit off the spot asked for, so the Resize landed on it).
# v2.18: the Gemini key is kept in your macOS Keychain (encrypted, no password to type), not in
#        a file. A key from the old ~/.cvt/gemini_api_key.txt is moved into the Keychain the
#        first time the window opens and the file is deleted. If the Keychain cannot be used
#        the key goes back to the 0600 file, and the window says so.
# v2.19: outpainting. The keep-everything-else tick is now a Wording choice: remove things (as
#        before), fill the black area (for the new cvt_NanoBananaOutpaintCanvas macro; the prompt
#        may be empty), or none. The frame is sent with its alpha flattened onto black (Gemini
#        cannot use an alpha, so the black is what it fills). The nearest Gemini aspect ratio
#        (when the frame is within 3% of one) is sent with the request, and the status line says
#        if the result came back in a different shape and the Resize therefore stretches it.
# v2.20: the Wording choice is called Prompt assist in the window, and the hint under section 1
#        is shorter: for an outpaint, choose "Fill the black area" and leave the prompt empty.
# v2.21: the Loaders (with their Resize and Uncrop) go to the nearest free spot beside the
#        selected node: the first row below it, then further right along that row, before it goes
#        down a row. Before, a busy comp could push them far below everything else.
# v2.22: new tick "Close this window when done" (section 3, on by default): after a successful
#        run the window closes by itself and shows the Fusion page again. It stays open when
#        there is something to read (a problem, a stretched result, or the Render completed box
#        could not be closed), or if the tick is off. The result is always printed to the Console.
# v2.23: the images go to ProjectMedia:/VFX/Nano Banana/ (in Fusion Studio comp:/Nano Banana/),
#        named like the other VFX folders; the old nano_banana folder setting is switched to it,
#        and images already saved there stay where they are. New model choice: Nano Banana 3.
#        The hotkey file is renumbered to match.
# v2.24: masks. Select the plate node and a mask node (Polygon, B-Spline, Magic Mask ...): the
#        script crops around the mask, sends the crop and the mask, and the model changes only the
#        white area of the mask, so the prompt can stay empty for a removal. Each result gets a
#        Resize, an Uncrop and a Merge over the plate through your mask, so nothing outside the mask
#        changes. New Mode choice: "New image from the prompt" makes a brand new image from the
#        prompt alone (in the comp's shape) and adds it as a Loader. The hotkey file is renumbered
#        to match.
# v3.00: renamed Nano Banana (was Nano Banana Edit Frame), as it now makes new images as well as
#        editing frames: cvt_nano_banana_v3.00.py with the hotkey file
#        cvt_nano_banana_hotkey_v3.00.fu (still Shift+Alt+G). Your settings and Gemini key carry over.
#        v2.24 was not released on its own; its masks and New image mode are part of this version.
# v3.01: new file names: <model>_<clip>_f<frame>_<kind>_<letter>, for example
#        nb3_B002C008_f1045_inpaint_A.jpg (kind: edit, inpaint with a mask, outpaint; a new image is
#        <model>_<clip>_new_<letter>). The model tag (nb3, nbpro, nb21, nb2, nb2lite) also starts the
#        Loader names (NB3_f1045_inpaint_A). The clip is the timeline clip's name (so a renamed Fusion
#        composition clip names the files), without its file extension. The Size list shows only the
#        sizes the chosen model makes, with their pixel sizes: Nano Banana 3 adds 8K and "Exact", which
#        returns the image at exactly the size sent (or the comp size for a new image), so nothing is
#        stretched. The hotkey file is renumbered to match.
# v3.02: new Nano Banana node (Fusion macro cvt_NanoBanana_v3.02.setting, in Effects > Macros). Put
#        the mask in the alpha of the picture you connect to Image (straight, not premultiplied);
#        connect up to three Reference images; type the prompt in the node and click Generate. The
#        node shows the result uncropped to the full frame with your mask in its alpha, and does
#        not merge it, so you can track and relight it first. Previous and Next step through every
#        take the node has made. With nothing connected to Image it makes a new image from the
#        prompt. Temporary nodes are now added with nothing selected, so Fusion never wires or
#        merges them into the comp. The hotkey file is renumbered to match.
# v3.03: Generate on the node no longer cancels itself: closing Fusion's Render completed boxes
#        could press Return, which clicked the progress window's Cancel. The script now only clicks
#        a box's OK button, and Return no longer cancels. Before its first take the node passes its
#        Image input straight through (it showed a small black placeholder); add the node again from
#        Effects > Macros to get this. The hotkey file and the macro are renumbered to match.
# v3.04: Size "Exact" works for small images: Nano Banana 3 refuses an exact size below its minimum
#        (a 410 x 511 crop came back "resolution is outside the supported size range"), so a smaller
#        image is asked for at the same shape scaled up to at least 1024 pixels on its short side,
#        and the Resize brings it back to the size sent. The hotkey file and the macro are
#        renumbered to match.
# v3.05: the node also adds each new take to the comp as its own Loader (with a Resize back to the
#        size sent and, for a crop, an Uncrop to the full plate), beside the node and connected to
#        nothing, like the script window does. The hotkey file and the macro are renumbered to match.
# v3.06: the node has a "Room around mask" slider (default 35%): how much of the picture around the
#        mask is sent with it, as a share of the mask's size. Less if the result pulls in too much,
#        more if it needs more to match. The hotkey file and the macro are renumbered to match.
# v3.07: the node is easier to read and set up: Wording is now Mode (Object removal, Outpainting,
#        Prompt only), Size lists only the sizes (a size the model does not make is reported when
#        you click Generate), the slider is "Context around mask", and the node has an API Key field:
#        paste your Gemini key there once and Generate saves it in your Keychain, clears the field
#        and hides it. With nothing connected and no take yet, the viewer shows how to start
#        instead of a tiny black image. The hotkey file and the macro are renumbered to match.
# v3.08: the window uses the node's names: Prompt assist is now Mode (Object removal, Outpainting,
#        Prompt only), and the first list (edit a frame or make a new image) is "Start from". The
#        Size list no longer says what costs the most. The hotkey file and the macro are renumbered
#        to match.
# v3.09: the node's API Key field is in a closed section at the bottom, so a newly added node no longer
#        shows it; the section hides once the key is saved. The temporary nodes Generate uses to
#        render the Image input, mask and references are placed out of view, so they no longer flash
#        up beside your nodes. The hotkey file and the macro are renumbered to match.
# v3.10: a Forget Key button in the node's API Key section removes the Gemini key from this Mac (the
#        Keychain item and the old key file) when you are done with the computer. The section now
#        stays at the bottom, closed, once a key is saved (only the field is hidden), so the button
#        can be reached. The Keychain item is renamed "CVT Nano Banana (Gemini key)"; a key saved
#        under the old name is moved over by itself. The hotkey file and the macro are renumbered.
# v3.11: Size "Exact" works for big images: Nano Banana 3 makes an exact size only up to 2048 pixels
#        a side (a 3840 x 3870 outpaint was refused), so a bigger image is asked for at the same
#        shape at most 2048 a side and resized back up, and the status says so (choose 4K or 8K for
#        more detail). The hotkey file and the macro are renumbered to match.
# v3.12: Fusion's "Render completed!" box is closed right after each frame is rendered, instead of
#        once all of them are done, so it no longer sits over the progress window. The hotkey file
#        and the macro are renumbered to match.
# v3.13: Object removal and Outpainting are one Mode, "Fill mask" (Mode is now Fill mask or Prompt
#        only). The node tells an outpaint from a removal by itself: when the area under the mask is
#        black (as the Outpaint Canvas leaves it) it asks Gemini to continue the scene and names the
#        files _outpaint_, otherwise it asks for a removal (_inpaint_). Nodes saved with Object
#        removal or Outpainting chosen use Fill mask. In the window, Fill mask with no mask node and
#        no prompt (or with an Outpaint Canvas node selected) outpaints the black areas. The hotkey file and the macro are
#        renumbered to match.
# v3.14: Fusion Studio no longer stops with "Could not turn 'ProjectMedia:/...' into a folder": Resolve
#        and Fusion Studio share the settings file, and a folder only one of them knows (ProjectMedia:
#        is Resolve's) is replaced by this app's own default (comp:/Nano Banana/ in Fusion Studio,
#        ProjectMedia:/VFX/Nano Banana/ in Resolve). The hotkey file and the macro are renumbered.
# v3.15: new Mode "Layers" (Nano Banana 3): one request gives back the background with the items
#        removed and filled in, plus each item as its own PNG with transparency, all lined up with the
#        frame. List the items in the prompt, one per line, back to front, or give a mask for each
#        (the node has four Layer Mask inputs; in the window, select the mask nodes with the plate).
#        Every layer comes in as a Loader and a Resize, stacked with Merges and connected to nothing.
#        "Use plate pixels in layers" fills each layer with your own plate, frozen on that frame,
#        instead of Gemini's 8-bit picture. An image with transparency from "Prompt only" keeps it
#        (its Loader multiplies by the alpha). In the window, the crop around a mask made of pixels (a
#        Magic Mask, or a picture's alpha) is now found in the right place, and Reference 2
#        and 3 no longer stop with "The Saver did not write a frame". The hotkey file and the macro are
#        renumbered to match.
# v3.16: the script never freezes, holds or retimes anything: "Use plate pixels in layers" takes the
#        picture connected to Image as it is (no Time Stretcher), so freeze the plate yourself before
#        the node. Every image that comes back repeats on all of the comp's frames; the Loaders used
#        to be empty before the render range's first frame. The hotkey file and the macro are
#        renumbered to match.
# v3.17: one file less to install: the node no longer needs cvt_NanoBanana_placeholder.png beside it, and
#        the file can be deleted (nodes already in your comps do not need it either). The hotkey file and
#        the macro are renumbered to match.
# v3.18: layers are multiplied by their alpha once, not twice (the Loader did it on its Import tab and
#        again on its Format tab), so soft edges are no longer dark and steam or hair no longer thin.
#        The hotkey file and the macro are renumbered to match.
# v3.19: a new image comes in exactly as it was generated: only a Loader, no Resize or Uncrop, and the
#        node shows it at its own size instead of stretched to the comp. Every model now sends PNGs, not
#        JPEGs: full color detail and no compression, at the same price (the files are bigger). The
#        hotkey file and the macro are renumbered to match.
# v3.20: file names start with the project and the clip:
#        <project>_<clip>_<model>_f<frame>_<kind>_<letter>, for example
#        NYC_sh010_nb3_f1045_inpaint_A.png (the project is cut at 30 characters, the clip at 40; a clip
#        name that starts with the project keeps it once; Fusion Studio has no project name). In
#        Resolve every new image also goes into the media pool, in a Nano Banana bin inside the VFX bin, to browse on the Edit page. Layers mode has a box for
#        each layer instead of one prompt split by Returns (Add Layer and Remove Last Layer on the
#        node); box 1 goes with Layer Mask 1, and so on. "Use plate pixels in layers" is now "Use
#        original pixels in layers". New checkbox "Keep shadows in layers": each item brings a soft
#        contact shadow, and the background stays clean. Fix: when the comp already had a Loader of the
#        same name, the new image's Resize was connected to the old Loader. Fix: no more false note
#        that the Render completed box could not be closed, which also kept the window open.
#        Fix: after the window was used in Fusion Studio, the node in Resolve saved its images in
#        Resolve's Templates folder instead of the project's VFX folder.
# v3.21: Layers mode has a Background box. Empty, the background is filled in with what would be behind
#        the items, as before; with text it is a new background that matches the items' light and camera,
#        for example for a green screen shot. The Layer boxes are now Cutout 1, Cutout 2 ... (Cutout 1 is
#        the one furthest back), so they are not mistaken for the background, and the files end in
#        background, cutout1_<item> and so on instead of L1_background, L2_<item>. Nodes added with
#        v3.20 keep working, without the Background box.
# v3.22: renumbered to match the macro (the node's prompt boxes are taller, so a long prompt can be read
#        without scrolling).
# v3.23: the nodes it adds are named with Fusion's tool type first, then the take, as in LTX Inpaint
#        Video: Loader_NB3_f1035_inpaint_B, Resize_..., Crop_Uncrop_..., MatteControl_... and
#        Dissolve_Solid_... for layers. Merges keep Fusion's own names (Merge1 ...).
# v3.24: the nodes it adds go to the left of the selected node and lower, each take a row flowing right
#        toward it (Loader, Resize, Uncrop, Merge): the first row 1.5 below the node, ending 2 left of it,
#        more takes below. If that spot is taken they go further down. Layers are one row each, flowing
#        into a column of Merges.
# v3.25: safer key handling: a key with a space, quote or line break in it is refused before it is
#        sent, and the settings file can only be changed by you.
# v3.26: released under the MIT License. The node has no Gemini key field any more: its first Generate
#        asks for the key in a window with a password box, so a key never goes into a comp, an
#        autosave, a project backup or a copied node. A key left in an older node's field is moved
#        into the Keychain and the field cleared and hidden.
# v3.27: the Gemini key window shows its whole first line (it was squashed) and opens more compact.
# v3.28: the Gemini key window says the key is private: in your Keychain under your login, sent only
#        to Google, never stored in the comp, the project or a file.
# v3.29: a Get a Key button in the Gemini key window opens Google AI Studio's API key page.
# v3.30: fixed: after you saved the key from the node, the progress window never opened and the Status
#        stayed on Working. Saving the key now ends that click (Status: click Generate again); a key
#        Gemini refuses is removed, so the next Generate asks for a new one.
# v3.31: fixed: the node's progress window flashed and vanished and nothing was made (a window left
#        from an earlier click stopped it). Every window now shares one event loop that carries on.
# v3.32: the prompt goes in each new Loader's Comments (Settings tab); a layer's Loader gets its
#        Cutout description, the background's the Background text.
# v3.33: in a color-managed project the pictures added to the media pool are tagged sRGB (ACES: IDT
#        sRGB (Texture) - CSC; DaVinci color managed: Input Color Space sRGB).
# v3.34: in ACES projects the media pool tag is Inverse sRGB Piecewise (Inverse Display D65).
# v3.35: renumbered to match the node (its credit and Comments say MIT License).
# Windows port (still v3.35): on Windows the request goes out with Python's urllib instead of curl, the
#        key is kept in Windows Credential Manager, and drive-letter and network folders work. The Mac
#        still uses curl and the Keychain. A key with characters a Gemini key never has is no longer
#        written to the fallback key file (both systems).
#
# Install location: Fusion/Scripts/Comp  (DaVinci Resolve and Fusion Studio; run via
#                   Workspace > Scripts, or with Shift+Alt+G from the hotkey file
#                   of the same version)
# ---------------------------------------------------------------------------
"""
cvt_nano_banana_v3.35.py
===================================

Edit a frame of your Fusion comp with a Nano Banana (Gemini) image model (optionally only
inside a mask), or make a new image from a prompt, and bring the result into the comp as a
Loader. Called Nano Banana Edit Frame before v3.00.

You need a Gemini API key (https://aistudio.google.com/apikey). Paste it into
the window once: it is kept in your macOS Keychain or Windows Credential Manager (encrypted
by your login), never inside the script or in a file. The GEMINI_API_KEY environment variable works too.
Each request is billed to your Google account, so the script only sends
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
  * Mode "New image from the prompt" sends no frame: Gemini makes a new image from the prompt,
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
  * A progress bar shows while Gemini works (usually 10 to 60
    seconds). The status line updates when the request finishes.
  * The image is sent with curl on a Mac (it ships with macOS) and with Python's own urllib on
    Windows, so nothing extra has to be installed.
  * The edited image can come back at a different size from the timeline;
    the aspect ratio normally matches the frame you sent.
"""

import os
import sys

VERSION = "3.35"  # the package's version must be the same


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
