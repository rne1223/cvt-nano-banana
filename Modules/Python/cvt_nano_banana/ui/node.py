"""The Nano Banana node's controls and its progress window."""

import threading
import time

from ..imaging import MASK_PAD
from ..platform.desktop import centered_geometry
from ..providers.base import ImageResult
from ..providers.gemini import SIZES
from ..providers.registry import MODELS
from .common import (
    BIG_FAIL_STYLE, BIG_WARNING_STYLE, HINT_STYLE, WARNING_STYLE, WINDOW_STYLE, WindowLoop, button_divider,
    progress_squares, ui_dispatcher, window_title)
from ..workflow import Cancelled

NODE_WORDINGS = ["fill", "none", "layers"]  # the node's Mode list, in its order (read by label first)
POLL_MS = 200      # how often the progress window looks at the request
POLL_SHARE = 0.15  # seconds of each look given to the request's thread; the rest is for the window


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


def ask_in_thread(shared, provider, key, request, count):
    """Send the requests one after another on a thread (no Fusion calls in it), so the window
    stays live. Progress, replies and "finished" go into `shared`; shared["cancel"] stops them."""
    def work():
        try:
            for n in range(1, count + 1):
                started = time.time()

                def tick(n=n, started=started):
                    waited = time.time() - started
                    share = 1 - 1 / (1 + waited / 45.0)
                    shared["fraction"] = 0.06 + 0.9 * ((n - 1) + share) / count
                    shared["text"] = "Image %d of %d: waiting for %s (%d s) ..." % (
                        n, count, provider.name, waited)
                    time.sleep(0.1)
                    return not shared["cancel"]

                shared["replies"].append(provider.generate(key, request, tick))
                if shared["cancel"]:
                    break
        except Exception as e:  # reported like a failed request
            shared["replies"].append(ImageResult(error="the request failed: %s" % e))
        finally:
            shared["finished"] = True

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()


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
    shared = {"cancel": False, "finished": False, "replies": [], "fraction": 0.06, "text": ""}
    state = {"started": False, "done": False, "gen": None,
             "result": (False, "Cancelled: nothing was changed.")}
    poll = ui.Timer({"ID": "NBPoll", "Interval": POLL_MS, "SingleShot": False})

    def progress(fraction, text):
        itm["Detail"].Text = "%s\n%s" % (progress_squares(fraction), text)

    def finish(result):
        state["result"], state["done"] = result, True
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

    def advance(value):
        """Run the job up to its requests (or to its end)."""
        try:
            if state["gen"] is None:
                state["gen"] = job(progress, lambda: shared["cancel"])
                request = next(state["gen"])
            else:
                request = state["gen"].send(value)
        except StopIteration as stop:
            finish(stop.value or (False, "Nothing came back."))
            return
        except Cancelled:
            finish((False, "Cancelled: nothing was changed."))
            return
        except Exception as e:  # shown in the window, never lost
            finish((False, "Something went wrong: %s" % e))
            return
        if shared["cancel"]:
            finish((False, "Cancelled: nothing was changed."))
            return
        progress(0.06, "Sending to %s ..." % request[0].name)
        ask_in_thread(shared, *request)
        poll.Start()

    def on_timeout(ev):
        who = ev["who"] if ev else ""
        if who == "NBStart" and not state["started"]:
            state["started"] = True
            advance(None)
        elif who == "NBPoll" and not state["done"]:
            if shared["text"]:
                progress(shared["fraction"], shared["text"] if not shared["cancel"] else "Cancelling ...")
            if not shared["finished"]:
                # Fusion's loop keeps Python to itself between events, so the request's thread runs only
                # while this handler sleeps. Without it a big reply is read so slowly that it times out.
                time.sleep(POLL_SHARE)
            if shared["finished"]:
                poll.Stop()
                advance(list(shared["replies"]))

    def on_close(ev):
        if state["done"] or not state["started"]:
            shared["cancel"] = True
            loop.exit()
        else:
            shared["cancel"] = True
            itm["Detail"].Text = "Cancelling ..."

    start = ui.Timer({"ID": "NBStart", "Interval": 150, "SingleShot": True})
    disp.On.Timeout = on_timeout  # timers report to the dispatcher, not to the window
    win.On.NBNode.Close = on_close
    win.On.Cancel.Clicked = on_close
    win.Show()
    start.Start()
    if not loop.run(win):
        shared["cancel"] = True  # the window was lost: stop the request
    try:
        poll.Stop()
    except Exception:
        pass
    win.Hide()
    return state["result"]
