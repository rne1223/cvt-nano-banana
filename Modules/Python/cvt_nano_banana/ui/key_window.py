"""The window that asks for the API key, and the node's old key field."""

import subprocess
import webbrowser

from ..common import IS_WINDOWS, KEY_STORE, SCRIPT_TITLE
from ..platform.desktop import centered_geometry
from ..platform.keystore import keychain_write, save_api_key
from ..providers.gemini import KEY_PAGE_URL
from .common import (
    HINT_STYLE, WARNING_STYLE, WINDOW_STYLE, WindowLoop, button_divider, section_heading, ui_dispatcher,
    window_title)


def node_key_field(parts):
    """The node's API Key input, or None (nodes added before v3.07 do not have it)."""
    try:
        for inp in (parts["NB_Alpha"].GetInputList() or {}).values():
            if inp.GetAttrs().get("INPS_ID") == "NBKey":
                return inp
    except Exception:
        pass
    return None


def show_key_field(parts, visible=False):
    """The node's API Key section holds only Forget Key (v3.26). A node added before v3.26 still has a
    Gemini key field: it is kept hidden, so a key is never typed into the comp, where autosaves, project
    backups and copies of the node would keep it. `visible` is kept for older callers and ignored."""
    try:
        inputs = {i.GetAttrs().get("INPS_ID"): i for i in (parts["NB_Alpha"].GetInputList() or {}).values()}
    except Exception:
        return

    def show(input_id, on):
        if input_id in inputs:
            try:
                inputs[input_id].SetAttrs({"INPB_IC_Visible": bool(on)})
            except Exception:
                pass

    show("NBKey", False)
    show("NBForget", True)
    show("NBKeySection", "NBForget" in inputs)


def key_window(fusion, bmd, refused=False):
    """Ask for the Gemini key in a small window with a password box, and save it in the Keychain.
    The key never goes into the comp. Returns True when a key was saved."""
    ui = fusion.UIManager
    disp = ui_dispatcher(fusion, bmd)
    loop = WindowLoop(disp)
    width, height = 520, 300
    intro = ("Gemini refused the saved key. Paste a new one." if refused else
             "Paste your Gemini API key once.")
    private = ("Your key is private:\n"
               "\u2022  Saved in your " + ("" if IS_WINDOWS else "macOS ") + KEY_STORE + ", locked to your login\n"
               "\u2022  Sent only to Google, never to Creative Video Tips\n"
               "\u2022  Not stored in the comp, the project or any file")
    win = disp.AddWindow({
        "ID": "NBKeyWin", "WindowTitle": window_title(), "Geometry": centered_geometry(width, height),
        "StyleSheet": WINDOW_STYLE,
    }, ui.VGroup({"Spacing": 6}, [
        section_heading(ui, "Gemini key", first=True),
        ui.Label({"Text": intro, "WordWrap": True, "StyleSheet": HINT_STYLE, "Weight": 0,
                  "MinimumSize": [0, 22]}),  # without a height a label is squashed
        ui.Label({"Text": private, "WordWrap": True, "StyleSheet": HINT_STYLE, "Weight": 0,
                  "MinimumSize": [0, 86]}),
        ui.LineEdit({"ID": "Key", "EchoMode": "Password", "PlaceholderText": "Paste your key here",
                     "Weight": 0}),
        ui.Label({"ID": "Note", "Text": "No key yet? Click Get a Key to open Google AI Studio "
                  "(aistudio.google.com/apikey). Google bills each image to your own account.",
                  "WordWrap": True, "StyleSheet": HINT_STYLE, "Weight": 0, "MinimumSize": [0, 46]}),
        *button_divider(ui, width - 24),
        ui.HGroup({"Weight": 0}, [
            ui.Button({"ID": "GetKey", "Text": "Get a Key", "Weight": 0}),
            ui.HGap(0, 1),
            ui.Button({"ID": "Cancel", "Text": "Cancel", "Weight": 0}),
            ui.Button({"ID": "Save", "Text": "Save Key", "Default": True, "Weight": 0}),
        ]),
    ]))
    itm = win.GetItems()
    state = {"saved": False}

    def on_save(ev):
        typed = (itm["Key"].Text or "").strip()
        if typed and save_api_key(typed) == "keychain":
            state["saved"] = True
            loop.exit()
            return
        itm["Key"].Text = ""
        itm["Note"].StyleSheet = WARNING_STYLE
        itm["Note"].Text = ("That key could not be saved in your %s. Check it was pasted whole, "
                            "with no spaces, and try again." % KEY_STORE)

    def on_close(ev):
        loop.exit()

    def on_get_key(ev):
        if IS_WINDOWS:
            if not webbrowser.open(KEY_PAGE_URL):
                itm["Note"].Text = "Could not open the browser: go to %s" % KEY_PAGE_URL
            return
        try:
            subprocess.Popen(["/usr/bin/open", KEY_PAGE_URL])  # the default browser; the window stays open
        except OSError as e:
            itm["Note"].Text = "Could not open the browser (%s): go to %s" % (e, KEY_PAGE_URL)

    win.On.GetKey.Clicked = on_get_key
    win.On.NBKeyWin.Close = on_close
    win.On.Cancel.Clicked = on_close
    win.On.Save.Clicked = on_save
    win.Show()
    loop.run(win)
    try:
        itm["Key"].Text = ""
    except Exception:
        pass
    win.Hide()
    return state["saved"]


def take_node_key(parts):
    """Save a key pasted in the node's API Key field in the Keychain, clear the field (so the key is
    not kept in the comp) and hide it once a key is saved. Returns an error message or ""."""
    ctl = parts["NB_Alpha"]
    try:
        typed = (ctl.GetInput("NBKey") or "").strip()
    except Exception:
        typed = ""
    if typed:
        try:
            ctl.SetInput("NBKey", "", 0)
        except Exception:
            pass
        if not keychain_write(typed):
            show_key_field(parts)
            return ("The key in this node's old API Key field could not be saved in your %s, so "
                    "the field was cleared and nothing was sent. Click Generate and paste it in the window."
                    % KEY_STORE)
        print("%s: moved the Gemini key from the node's old field into your %s." % (SCRIPT_TITLE, KEY_STORE))
    show_key_field(parts)
    return ""
