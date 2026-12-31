"""Where a run starts: the window, or a button of a Nano Banana node."""

import os
import sys

from .host import session
from .common import COMPUTER, IS_WINDOWS, KEY_STORE, SCRIPT_TITLE
from .host.nodes import node_parts, read_takes, set_status, show_take, take_status
from .host.session import get_resolve
from .platform.keystore import forget_key, keychain_read
from .providers.registry import provider_for
from .settings import load_settings
from .ui.key_window import key_window, show_key_field, take_node_key
from .ui.node import node_progress_window, node_values
from .ui.window import show_window
from .workflow import node_generate

NODE_DATA_KEY = "cvt_nano_banana.node"   # the node's buttons set "<action>|<node name>" here


def run_node(fusion, comp, bmd, request):
    """A button on a Nano Banana node was clicked: request is "<action>|<node name>"."""
    action, _, name = request.partition("|")
    node = comp.FindTool(name) if name else None
    if node is None:
        print("%s: could not find the node '%s'." % (SCRIPT_TITLE, name))
        return 1
    parts, missing = node_parts(node)
    if missing:
        print("%s: '%s' is not a Nano Banana node (missing %s)." % (SCRIPT_TITLE, name, ", ".join(missing)))
        return 1
    try:
        comp.CurrentFrame.FlowView.Select()  # nothing selected, so new temporary nodes stay unwired
    except Exception:
        pass
    try:
        if action == "forget":
            removed = forget_key()
            show_key_field(parts)
            still = keychain_read() or os.environ.get("GEMINI_API_KEY", "").strip()
            if removed and not still:
                message = ("The Gemini key is removed from this %s. To stop it working anywhere, also "
                           "delete it at aistudio.google.com/apikey." % COMPUTER)
            elif still:
                message = ("A Gemini key is still found (the GEMINI_API_KEY setting, or a %s this "
                           "script cannot change): remove it there."
                           % ("Credential Manager entry" if IS_WINDOWS else "keychain"))
            else:
                message = "No Gemini key was saved on this %s." % COMPUTER
            set_status(parts, message)
            print("%s: Forget Key: removed %s." % (SCRIPT_TITLE, ", ".join(removed) or "nothing"))
            return 0
        problem = take_node_key(parts)
        if problem:
            set_status(parts, problem)
            return 1
        if action in ("previous", "next"):
            takes, index = read_takes(node)
            if not takes:
                set_status(parts, "No takes yet: click Generate.")
                return 0
            index = (index + (1 if action == "next" else -1)) % len(takes)
            comp.StartUndo("Nano Banana take")
            try:
                show_take(comp, node, parts, takes, index)
            finally:
                comp.EndUndo(True)
            set_status(parts, take_status(takes, index))
            print("%s: %s shows %s" % (SCRIPT_TITLE, node.Name, take_status(takes, index)))
            return 0
        values = node_values(parts, load_settings())
        provider = provider_for(values["model"])
        if provider.needs_key and not provider.key():
            # One window per click: a second window opened after the key window in the same run never
            # showed (v3.26-3.29), so the key window ends this click and Generate is clicked again.
            if key_window(fusion, bmd):
                set_status(parts, "Key saved in your %s. Click Generate again." % KEY_STORE)
                return 0
            set_status(parts, "No Gemini key, so nothing was sent. Click Generate and paste your key in "
                              "the window that opens.")
            return 1
        set_status(parts, "Working ...")
        ok, message = node_progress_window(
            fusion, bmd, lambda progress, cancelled: node_generate(fusion, comp, node, parts, values,
                                                                   progress, cancelled))
        set_status(parts, message if ok or message.startswith("Cancelled") else "Nothing changed: " + message)
        if not ok and provider.needs_key and "api key" in message.lower() and ("not valid" in message.lower() or "invalid" in message.lower()):
            forget_key()  # Gemini refused it: remove it, so the next Generate asks for a new one
            set_status(parts, "Gemini refused the API key, so it was removed from your %s. Click "
                              "Generate to paste a new one." % KEY_STORE)
        print("%s: %s: %s" % (SCRIPT_TITLE, node.Name, message))
        return 0 if ok else 1
    finally:
        try:
            comp.SetActiveTool(node)  # the Inspector shows the node again
        except Exception:
            pass


def main(resolve_app=None, fusion=None, comp=None, bmd=None):
    """Run once. The launcher passes on what Fusion gives a script as globals (None when it did not)."""
    session.resolve = resolve_app
    if IS_WINDOWS:
        try:  # a prompt in another alphabet must not stop the job when it is printed
            sys.stdout.reconfigure(errors="replace")
        except Exception:  # Fusion's own console object
            pass
    if fusion is None:
        resolve_app = resolve_app or get_resolve()
        fusion = resolve_app.Fusion() if resolve_app is not None else None
    if fusion is None:
        print("%s: could not connect to Fusion. Run this script from Workspace > Scripts on the "
              "Fusion page." % SCRIPT_TITLE)
        return 1

    comp = comp or fusion.GetCurrentComp()
    if comp is None:
        print("%s: no Fusion comp is open. Go to the Fusion page and run the script again."
              % SCRIPT_TITLE)
        return 1

    if bmd is None:
        try:
            import BlackmagicFusion as bmd
        except ImportError:
            print("%s: could not open the window (BlackmagicFusion module not found)." % SCRIPT_TITLE)
            return 1

    # A button on a Nano Banana node sets this before it runs the script.
    try:
        request = comp.GetData(NODE_DATA_KEY) or ""
    except Exception:
        request = ""
    if request:
        comp.SetData(NODE_DATA_KEY, "")
        return run_node(fusion, comp, bmd, request)

    show_window(fusion, comp, bmd, load_settings())
    return 0
