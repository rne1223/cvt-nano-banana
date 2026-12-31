"""The Nano Banana node's controls and its progress window."""

from ..imaging import MASK_PAD
from ..platform.desktop import centered_geometry
from ..providers.gemini import SIZES
from ..providers.registry import MODELS
from .common import (
    BIG_FAIL_STYLE, BIG_WARNING_STYLE, HINT_STYLE, WARNING_STYLE, WINDOW_STYLE, WindowLoop, button_divider,
    progress_squares, ui_dispatcher, window_title)
from .job import JobRunner

NODE_WORDINGS = ["fill", "none", "layers"]  # the node's Mode list, in its order (read by label first)


def wording_from_label(label):
    """The Mode key for a label of the node's Mode list, of this or an older macro, or None."""
    label = (label or "").strip().lower()
    if not label:
        return None
    if label.startswith("layer"):
        return "layers"
    if "prompt" in label or label.startswith("none") or "don't" in label or "do not" in label:
        return "none"
    return "fill"  # Fill mask, Object removal, Outpainting, Remove things, Fill the black area


def node_values(parts, settings):
    """The node's own controls, with the settings file for what the node does not have."""
    ctl = parts["NB_Alpha"]

    def number(name, default=0):
        try:
            return int(round(float(ctl.GetInput(name))))
        except (TypeError, ValueError):
            return default

    model_ids = [mid for _, mid in MODELS]
    values = dict(settings)
    values["prompt"] = ctl.GetInput("NBPrompt") or ""
    index = number("NBWording")
    label = None
    try:  # the list's own labels: a node made before v3.13 has three choices
        labels = ctl.NBWording.GetAttrs()["INPST_ComboControl_String"] or {}
        label = labels.get(index + 1, labels.get(str(index + 1), labels.get(float(index + 1))))
    except Exception:
        pass
    values["wording"] = (wording_from_label(label) or
                         NODE_WORDINGS[max(0, min(len(NODE_WORDINGS) - 1, index))])
    values["model"] = model_ids[max(0, min(len(model_ids) - 1, number("NBModel", len(model_ids) - 1)))]
    values["size"] = SIZES[max(0, min(len(SIZES) - 1, number("NBSize")))]
    values["variations"] = max(1, min(3, number("NBVariations") + 1))
    values["plate_pixels"] = bool(number("NBPlate"))  # nodes added before v3.15 do not have it
    values["shadows"] = bool(number("NBShadows"))     # nor before v3.20
    values["background"] = ctl.GetInput("NBBackground") or ""  # nor before v3.21
    count = number("NBLayerCount", 0)
    # The Cutout boxes shown; None: a node added before v3.20, with one line of the prompt for each layer.
    values["layers"] = [ctl.GetInput("NBLayer%d" % n) or "" for n in range(1, count + 1)] if count else None
    room = ctl.GetInput("NBRoom")  # percent; nodes added before v3.06 do not have it
    try:
        values["room"] = max(0.0, min(2.0, float(room) / 100.0)) if room is not None else MASK_PAD
    except (TypeError, ValueError):
        values["room"] = MASK_PAD
    return values


def node_progress_window(fusion, bmd, job):
    """A small window with a progress bar and Cancel while `job(progress, cancelled)` runs (a
    generator, see node_generate). It closes itself when the job went well; otherwise it shows why,
    with a Close button."""
    ui = fusion.UIManager
    disp = ui_dispatcher(fusion, bmd)
    loop = WindowLoop(disp)
    width, height = 520, 190
    win = disp.AddWindow({
        "ID": "NBNode", "WindowTitle": window_title(), "Geometry": centered_geometry(width, height),
        "StyleSheet": WINDOW_STYLE,
    }, ui.VGroup({"Spacing": 6}, [
        ui.Label({"ID": "Status", "Text": "WORKING - DO NOT TOUCH THE COMP", "StyleSheet": BIG_WARNING_STYLE,
                  "Weight": 0}),
        ui.Label({"ID": "Detail", "Text": progress_squares(0) + "\nStarting ...", "WordWrap": True,
                  "StyleSheet": HINT_STYLE, "Weight": 1}),
        ui.VGap(4, 0),
        *button_divider(ui, width - 24),
        ui.HGroup({"Weight": 0}, [
            ui.HGap(0, 1),
            ui.Button({"ID": "Cancel", "Text": "Cancel", "Weight": 0}),  # not Default: Return must not cancel
        ]),
    ]))
    itm = win.GetItems()
    state = {"result": (False, "Cancelled: nothing was changed.")}

    def progress(fraction, text):
        itm["Detail"].Text = "%s\n%s" % (progress_squares(fraction), text)

    def finish(result):
        state["result"] = result
        if result[0]:
            loop.exit()
            return
        itm["Status"].Text = "CANCELLED" if result[1].startswith("Cancelled") else "NOTHING WAS CHANGED"
        itm["Status"].StyleSheet = BIG_FAIL_STYLE
        itm["Detail"].StyleSheet = WARNING_STYLE
        itm["Detail"].Text = result[1]
        itm["Cancel"].Text = "Close"
        try:
            itm["Cancel"].Default = True  # the window now only shows the result: Close is the teal button
        except Exception:
            pass

    runner = JobRunner(ui, disp, progress, finish)

    def on_close(ev):
        if runner.running:
            runner.cancel()
        else:
            loop.exit()

    win.On.NBNode.Close = on_close
    win.On.Cancel.Clicked = on_close
    win.Show()
    runner.start(job)
    loop.run(win)
    runner.stop()
    win.Hide()
    return state["result"]
