"""The script's main window."""

import os

from ..common import KEY_STORE, SCRIPT_TITLE
from ..host.nodes import pick_layer_nodes, pick_nodes
from ..host.paths import default_out_dir, real_path
from ..host.session import host_is_resolve
from ..platform.desktop import centered_geometry
from ..platform.keystore import load_api_key, save_api_key
from ..prompts import MAX_LAYERS, MODES, WORDINGS
from ..providers.comfyui import DEFAULT_ADDRESS
from ..providers.registry import MODELS, provider_for
from ..settings import VARIATIONS, default_settings, save_settings
from .common import (
    BIG_DONE_STYLE, BIG_FAIL_STYLE, BIG_WARNING_STYLE, HEADING_STYLE, HINT_STYLE, WARNING_STYLE,
    WINDOW_STYLE, WindowLoop, button_divider, progress_squares, section_heading, ui_dispatcher, window_title)
from ..workflow import edit_current_frame
from .job import JobRunner

WINDOW_HEIGHT = 860  # measured in Resolve; the window opens at its real height

KEY_SAVED_TEXT = "Key saved in your %s. Nothing to enter. Paste a new key here only to replace it." % KEY_STORE
KEY_MISSING_TEXT = "Paste your Gemini key once. It is kept in your %s, not in the script." % KEY_STORE


def show_window(fusion, comp, bmd, settings):
    ui = fusion.UIManager
    is_resolve = host_is_resolve(fusion)
    app_name = "Resolve" if is_resolve else "Fusion Studio"
    # A folder typed in the other app (ProjectMedia: or comp:) does not work here.
    wrong_app = "projectmedia:" if not is_resolve else "comp:"
    if settings["output_dir"].lower().startswith(wrong_app):
        settings["output_dir"] = default_out_dir(is_resolve)
    disp = ui_dispatcher(fusion, bmd)
    loop = WindowLoop(disp)

    width = 640
    model_labels = [label for label, _ in MODELS]
    model_ids = [mid for _, mid in MODELS]
    try:
        model_index = model_ids.index(settings["model"])
    except ValueError:
        model_index = 0

    win = disp.AddWindow(
        {"ID": "Main", "WindowTitle": window_title(),
         "Geometry": centered_geometry(width, WINDOW_HEIGHT), "StyleSheet": WINDOW_STYLE},
        ui.VGroup({"Spacing": 4}, [
            section_heading(ui, "1. What should change?", first=True),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Start from", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.ComboBox({"ID": "Mode", "Weight": 0}),
                ui.HGap(16, 0),
                ui.Label({"Text": "Mode", "Weight": 0}),
                ui.ComboBox({"ID": "Wording", "Weight": 0}),
                ui.HGap(0, 1),
            ]),
            ui.Label({"ID": "Hint", "Text": "", "Weight": 0, "StyleSheet": HINT_STYLE, "WordWrap": True,
                      "MinimumSize": [0, 46]}),
            # The prompt, or in Mode Layers a box for each layer.
            ui.Stack({"ID": "Boxes", "Weight": 1}, [
                ui.VGroup({"Weight": 1}, [
                    ui.TextEdit({"ID": "Prompt", "PlainText": settings["prompt"],
                                 "MinimumSize": [0, 110], "Weight": 1}),
                ]),
                ui.VGroup({"Weight": 1, "Spacing": 3}, [
                    ui.HGroup({"Weight": 0, "Spacing": 8}, [
                        ui.Label({"Text": "Background (optional)", "Weight": 0, "MinimumSize": [150, 0]}),
                        ui.LineEdit({"ID": "Background", "Text": settings["background"]}),
                    ]),
                ] + [
                    ui.HGroup({"Weight": 0, "Spacing": 8}, [
                        ui.Label({"Text": "Cutout %d%s" % (n, " (furthest back)" if n == 1 else ""), "Weight": 0,
                                  "MinimumSize": [150, 0]}),
                        ui.LineEdit({"ID": "Layer%d" % n, "Text": settings["layers"][n - 1]}),
                    ]) for n in range(1, MAX_LAYERS + 1)
                ] + [
                    ui.HGroup({"Weight": 0, "Spacing": 16}, [
                        ui.CheckBox({"ID": "PlatePixels", "Text": "Use original pixels in layers",
                                     "Checked": bool(settings.get("plate_pixels", False)), "Weight": 0}),
                        ui.CheckBox({"ID": "Shadows", "Text": "Keep shadows in layers",
                                     "Checked": bool(settings.get("shadows", False)), "Weight": 0}),
                        ui.HGap(0, 1),
                    ]),
                    ui.VGap(0, 1),
                ]),
            ]),
            ui.VGap(4, 0),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Nodes", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.Label({"ID": "Nodes", "Text": "", "Weight": 1, "StyleSheet": HINT_STYLE}),
            ]),

            section_heading(ui, "2. Model"),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Model", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.ComboBox({"ID": "Model", "Weight": 0}),
                ui.HGap(0, 1),
            ]),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Size", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.ComboBox({"ID": "Size", "Weight": 0}),
                ui.HGap(0, 1),
            ]),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Variations", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.ComboBox({"ID": "Variations", "Weight": 0}),
                ui.HGap(0, 1),
            ]),

            section_heading(ui, "3. Output"),
            ui.HGroup({"Weight": 0, "Spacing": 8}, [
                ui.Label({"Text": "Save to", "Weight": 0, "MinimumSize": [90, 0]}),
                ui.LineEdit({"ID": "OutDir", "Text": settings["output_dir"]}),
                ui.Button({"ID": "Browse", "Text": "Browse...", "Weight": 0}),
            ]),
            ui.HGroup({"Weight": 0, "Spacing": 16}, [
                ui.CheckBox({"ID": "AddResize", "Text": "Add Resize and Uncrop nodes after each Loader",
                             "Checked": bool(settings.get("add_resize", True)), "Weight": 0}),
                ui.CheckBox({"ID": "AutoClose", "Text": "Close this window when done",
                             "Checked": bool(settings.get("auto_close", True)), "Weight": 0}),
                ui.HGap(0, 1),
            ]),

            section_heading(ui, "4. Service"),
            # The Gemini key or, for a model that needs none, where ComfyUI is.
            ui.Stack({"ID": "Service", "Weight": 0}, [
                ui.HGroup({"Weight": 0, "Spacing": 8}, [
                    ui.Label({"Text": "Gemini key", "Weight": 0, "MinimumSize": [90, 0]}),
                    ui.LineEdit({"ID": "Key", "EchoMode": "Password",
                                 "PlaceholderText": KEY_SAVED_TEXT if load_api_key("") else KEY_MISSING_TEXT}),
                ]),
                ui.HGroup({"Weight": 0, "Spacing": 8}, [
                    ui.Label({"Text": "ComfyUI at", "Weight": 0, "MinimumSize": [90, 0]}),
                    ui.LineEdit({"ID": "Address", "Text": settings["comfyui_address"],
                                 "PlaceholderText": DEFAULT_ADDRESS}),
                    ui.CheckBox({"ID": "FreeMemory", "Text": "Free its memory after each job",
                                 "Checked": bool(settings["comfyui_free_memory"]), "Weight": 0}),
                ]),
            ]),

            ui.VGap(6, 0),
            ui.Label({"ID": "Status", "Text": "READY", "Weight": 0, "StyleSheet": HEADING_STYLE,
                      "MinimumSize": [0, 24]}),
            ui.Label({"ID": "Detail", "Text": "Click the node you want to edit (and a mask node), put "
                      "the playhead on the frame, then click Generate.", "Weight": 0, "WordWrap": True,
                      "StyleSheet": HINT_STYLE, "MinimumSize": [0, 66]}),
            *button_divider(ui, width - 24),
            ui.HGroup({"Weight": 0}, [
                ui.HGap(0, 1),
                ui.Button({"ID": "Cancel", "Text": "Cancel", "Weight": 0}),
                ui.Button({"ID": "Generate", "Text": "Generate", "Weight": 0, "Default": True}),
            ]),
        ]),
    )
    itm = win.GetItems()
    itm["Model"].AddItems(model_labels)
    itm["Model"].CurrentIndex = model_index
    size_keys = []

    def fill_sizes(wanted):
        """Put the chosen model's sizes in the Size list, keeping `wanted` if the model makes it."""
        model = model_ids[max(0, itm["Model"].CurrentIndex)]
        provider = provider_for(model)
        itm["Service"].CurrentIndex = 0 if provider.needs_key else 1
        size_keys[:] = provider.sizes(model)
        itm["Size"].Clear()
        itm["Size"].AddItems([provider.size_label(model, k) for k in size_keys])
        itm["Size"].CurrentIndex = size_keys.index(wanted) if wanted in size_keys else 0

    fill_sizes(settings.get("size"))
    itm["Wording"].AddItems([label for label, _, _ in WORDINGS])
    wording_keys = [k for _, k, _ in WORDINGS]
    itm["Wording"].CurrentIndex = (wording_keys.index(settings["wording"])
                                   if settings.get("wording") in wording_keys else 0)
    itm["Mode"].AddItems([label for label, _ in MODES])
    mode_keys = [k for _, k in MODES]
    itm["Mode"].CurrentIndex = mode_keys.index(settings["mode"]) if settings.get("mode") in mode_keys else 0
    itm["Variations"].AddItems(VARIATIONS)
    itm["Variations"].CurrentIndex = (VARIATIONS.index(str(settings["variations"]))
                                      if str(settings["variations"]) in VARIATIONS else 0)

    def live_comp():
        return fusion.GetCurrentComp() or comp

    def show_nodes(ev=None):
        """The hint, and which nodes will be used, for the current mode and selection."""
        new_image = mode_keys[max(0, itm["Mode"].CurrentIndex)] == "new"
        itm["Wording"].Enabled = not new_image
        layers = not new_image and wording_keys[max(0, itm["Wording"].CurrentIndex)] == "layers"
        itm["Boxes"].CurrentIndex = 1 if layers else 0
        itm["AddResize"].Enabled = not new_image  # a new image comes in as it was generated
        if itm["Status"].Text == "READY":
            itm["Detail"].Text = ("Type the prompt, then click Generate." if new_image else
                                  "Click the node you want to edit (and a mask node), put the playhead "
                                  "on the frame, then click Generate.")
        if new_image:
            itm["Hint"].Text = ("Describe the image you want. The new image has the comp's shape and comes in "
                                "as a Loader, at the size it was generated.")
            itm["Nodes"].Text = "None needed: only the prompt is sent."
            return
        if layers:
            itm["Hint"].Text = ("Say what to cut out, back to front. Background: empty fills in what is behind the "
                                "items; text makes a new one that matches them (green screen). Selected mask "
                                "nodes go with the cutouts by number. Nano Banana 3 only.")
            try:
                plate, masks = pick_layer_nodes(live_comp())
            except Exception:
                plate, masks = None, []
            itm["Nodes"].Text = ("No node selected. Click the plate (and any mask nodes) first." if plate is None else
                                 "Frame: %s   Masks: %s" % (plate.Name, ", ".join(
                                     "%d %s" % (n, t.Name) for n, t in enumerate(masks, 1)) or "none"))
            return
        itm["Hint"].Text = ("Describe the change to the selected node's frame. Select a mask node too to change "
                            "only the masked area (with Mode \"Fill mask\" no prompt is needed). To outpaint: "
                            "Mode \"Fill mask\", empty prompt.")
        try:
            plate, mask = pick_nodes(live_comp())
        except Exception:
            plate, mask = None, None
        if plate is None:
            itm["Nodes"].Text = "No node selected. Click the plate (and a mask node) first."
        elif mask is None:
            itm["Nodes"].Text = "Frame: %s   Mask: none" % plate.Name
        else:
            itm["Nodes"].Text = "Frame: %s   Mask: %s (crop around it, Merge back through it)" % (
                plate.Name, mask.Name)

    def current_values():
        return {
            "prompt": itm["Prompt"].PlainText,
            "mode": mode_keys[max(0, itm["Mode"].CurrentIndex)],
            "model": model_ids[max(0, itm["Model"].CurrentIndex)],
            "size": size_keys[max(0, itm["Size"].CurrentIndex)] if size_keys else "Default",
            "variations": VARIATIONS[max(0, itm["Variations"].CurrentIndex)],
            "add_resize": bool(itm["AddResize"].Checked),
            "auto_close": bool(itm["AutoClose"].Checked),
            "wording": wording_keys[max(0, itm["Wording"].CurrentIndex)],
            "plate_pixels": bool(itm["PlatePixels"].Checked),
            "shadows": bool(itm["Shadows"].Checked),
            "layers": [itm["Layer%d" % n].Text for n in range(1, MAX_LAYERS + 1)],
            "background": itm["Background"].Text,
            "output_dir": itm["OutDir"].Text.strip() or default_settings()["output_dir"],
            "key": itm["Key"].Text,
            "comfyui_address": itm["Address"].Text.strip() or DEFAULT_ADDRESS,
            "comfyui_free_memory": bool(itm["FreeMemory"].Checked),
        }

    state = {"done": False, "closing": False, "values": None}

    def on_close(ev):
        """Cancel, or the window's own close button."""
        if runner.running:
            runner.cancel()
        else:
            loop.exit()

    def on_window_close(ev):
        state["closing"] = True  # a running job is stopped first
        on_close(ev)

    def on_browse(ev):
        start = real_path(fusion, itm["OutDir"].Text)
        chosen = fusion.RequestDir(start if os.path.isdir(start) else os.path.expanduser("~"))
        if chosen:
            itm["OutDir"].Text = str(chosen)

    def progress(fraction, text):
        itm["Detail"].Text = ("%s\n%s\nPlease wait until this window says DONE."
                              % (progress_squares(fraction), text))

    def on_generate(ev):
        if state["done"]:  # the teal button says Close after a finished run
            on_close(ev)
            return
        values = current_values()
        show_nodes()  # the selection may have changed since the window opened
        if values["key"].strip():  # remember a typed key now, even if this run then fails
            where = save_api_key(values["key"])
            itm["Key"].Text = ""
            itm["Key"].PlaceholderText = (KEY_SAVED_TEXT if where == "keychain" else
                                          "Key saved in ~/.cvt (the %s could not be used). Paste a new key only to replace it." % KEY_STORE
                                          if where == "file" else KEY_MISSING_TEXT)
        comfyui = {k: values[k] for k in ("comfyui_address", "comfyui_free_memory")}
        if any(settings[k] != v for k, v in comfyui.items()):  # read from the settings when they are used
            settings.update(comfyui)
            save_settings(settings)
        itm["Status"].StyleSheet = BIG_WARNING_STYLE
        itm["Status"].Text = "WORKING - DO NOT TOUCH %s" % app_name.upper()
        itm["Detail"].StyleSheet = HINT_STYLE
        itm["Generate"].Enabled = False

        progress(0, "Starting ...")
        state["values"] = values
        runner.start(lambda progress, cancelled: edit_current_frame(fusion, live_comp(), values, progress,
                                                                    cancelled))

    def finish(result):
        """The job started by on_generate has ended."""
        ok, message = result
        values = state["values"]
        itm["Generate"].Enabled = True
        itm["Status"].StyleSheet = BIG_DONE_STYLE if ok else BIG_FAIL_STYLE
        itm["Status"].Text = ("DONE - you can close this window" if ok else
                              "CANCELLED" if message.startswith("Cancelled") else "NOTHING WAS ADDED")
        itm["Detail"].StyleSheet = HINT_STYLE if ok else WARNING_STYLE
        itm["Detail"].Text = message
        print("%s: %s" % (SCRIPT_TITLE, message))
        # Remember the options (never the key in the settings file).
        settings.update({k: values[k] for k in ("prompt", "mode", "model", "size", "variations", "add_resize", "auto_close", "wording",
                                             "plate_pixels", "shadows", "layers", "background", "output_dir")})
        save_settings(settings)
        if state["closing"]:
            loop.exit()
            return
        if ok and values["auto_close"] and not values.get("_attention"):
            print("%s: closing the window (Close this window when done is ticked)." % SCRIPT_TITLE)
            loop.exit()
            return
        if ok:
            # Something has changed, so Cancel would promise too much: the teal button is now Close.
            itm["Generate"].Text = "Close"
            itm["Cancel"].Enabled = False
            state["done"] = True

    def on_edit(ev):
        """The prompt or an option changed after a finished run: Generate may be used again."""
        if state["done"] and not runner.running:
            state["done"] = False
            itm["Generate"].Enabled = True
            itm["Generate"].Text = "Generate"
            itm["Cancel"].Enabled = True

    for box in ["Prompt", "Background", "Address"] + ["Layer%d" % n for n in range(1, MAX_LAYERS + 1)]:
        setattr(getattr(win.On, box), "TextChanged", on_edit)
    for combo in ("Size", "Variations"):
        setattr(getattr(win.On, combo), "CurrentIndexChanged", on_edit)

    def on_model(ev):
        on_edit(ev)
        current = size_keys[max(0, itm["Size"].CurrentIndex)] if size_keys else "Default"
        fill_sizes(current)

    win.On.Model.CurrentIndexChanged = on_model

    def on_mode(ev):
        on_edit(ev)
        show_nodes()

    win.On.Mode.CurrentIndexChanged = on_mode
    win.On.Wording.CurrentIndexChanged = on_mode
    show_nodes()
    runner = JobRunner(ui, disp, progress, finish)
    win.On.Main.Close = on_window_close
    win.On.Cancel.Clicked = on_close
    win.On.Browse.Clicked = on_browse
    win.On.Generate.Clicked = on_generate

    win.Show()
    loop.run(win)
    runner.stop()
    win.Hide()
