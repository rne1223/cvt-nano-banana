"""The Resolve app. Fusion gives it to the launcher as a global, which modules cannot see, so app.main puts
it here."""

import os
import sys

from ..common import IS_WINDOWS, SCRIPT_TITLE

resolve = None


def host_is_resolve(fusion):
    """True on the Fusion page in DaVinci Resolve, False in Fusion Studio."""
    if resolve is not None:
        return True
    try:
        return fusion.GetResolve() is not None
    except Exception:
        return False


def get_resolve():
    """Return the Resolve application object, or None if it can't be reached."""
    if resolve is not None:
        return resolve

    if IS_WINDOWS:
        api = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Blackmagic Design",
                           "DaVinci Resolve", "Support", "Developer", "Scripting")
        lib = os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Blackmagic Design",
                           "DaVinci Resolve", "fusionscript.dll")
    else:
        api = "/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting"
        lib = "/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Libraries/Fusion/fusionscript.so"
    api = os.environ.get("RESOLVE_SCRIPT_API", api)
    lib = os.environ.get("RESOLVE_SCRIPT_LIB", lib)
    os.environ["RESOLVE_SCRIPT_API"] = api
    os.environ["RESOLVE_SCRIPT_LIB"] = lib
    modules = os.path.join(api, "Modules")
    if modules not in sys.path:
        sys.path.append(modules)

    try:
        import DaVinciResolveScript as dvr_script
    except ImportError:
        print("%s: could not import DaVinciResolveScript. Is DaVinci Resolve Studio installed?"
              % SCRIPT_TITLE)
        return None
    return dvr_script.scriptapp("Resolve")
