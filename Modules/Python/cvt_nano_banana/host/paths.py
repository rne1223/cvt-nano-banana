"""Folders, and the names of the project and the clip."""

import os
import re

from . import session
from ..common import IS_WINDOWS
from .session import get_resolve
from ..naming import MEDIA_EXTENSION, name_stem, safe_name
from ..settings import OUT_DIR_RESOLVE, OUT_DIR_STUDIO


def default_out_dir(is_resolve):
    return OUT_DIR_RESOLVE if is_resolve else OUT_DIR_STUDIO


def is_windows_path(path):
    """True for a full Windows path: C:\\folder, C:/folder or \\\\server\\share."""
    return bool(re.match(r"[A-Za-z]:[\\/]|\\\\", path))


def unmapped(path):
    """True when a path still has a path name this app does not know (ProjectMedia: in Fusion
    Studio) or a %{...} token, so it is not a real folder."""
    return (":" in path and not path.startswith("/") and not is_windows_path(path)) or "%{" in path


def host_out_dir(fusion, comp, text, is_resolve):
    """The real output folder for `text`, or this app's own default when `text` only means something
    in the other app (the settings file is shared by Resolve and Fusion Studio). Returns
    (folder, text used)."""
    text = text or default_out_dir(is_resolve)
    if is_resolve and text.lower().startswith("comp:"):  # in Resolve that is its Templates folder
        text = default_out_dir(is_resolve)
    out_dir = real_path(fusion, text, comp)
    if unmapped(out_dir) and text != default_out_dir(is_resolve):
        text = default_out_dir(is_resolve)
        out_dir = real_path(fusion, text, comp)
    return out_dir, text


def real_path(fusion, text, comp=None):
    """Turn a typed path (a Resolve path name such as ProjectMedia:/Stills/, or ~) into a real one."""
    text = (text or "").strip()
    if ":" in text and not text.startswith(("/", "~")) and not is_windows_path(text):
        try:
            mapped = (comp or fusion).MapPath(text)
        except Exception:
            mapped = None
        if mapped and mapped != text:
            text = str(mapped)
    text = os.path.expanduser(text)
    if IS_WINDOWS and is_windows_path(text):  # one kind of slash, as Resolve's media pool gives paths
        text = os.path.normpath(text)
    return text


def timeline_clip_name(fusion):
    """The name of the timeline clip whose comp is open on the Fusion page (a renamed Fusion
    composition clip gives its new name), without a file extension; "" if Resolve cannot say."""
    try:
        res = session.resolve or fusion.GetResolve()
        timeline = res.GetProjectManager().GetCurrentProject().GetCurrentTimeline()
        item = timeline.GetCurrentVideoItem() if timeline else None
        name = item.GetName() if item else ""
    except Exception:
        name = ""
    return MEDIA_EXTENSION.sub("", (name or "").strip())


def project_name():
    """The open Resolve project's name, or ""."""
    try:
        return get_resolve().GetProjectManager().GetCurrentProject().GetName() or ""
    except Exception:
        return ""


def source_name(comp, tool, is_resolve=True, fusion=None):
    """The start of the file names: the project and the clip (see name_stem)."""
    return name_stem(project_name() if is_resolve else "", clip_name(comp, tool, is_resolve, fusion))


def clip_name(comp, tool, is_resolve=True, fusion=None):
    """The shot's name for the files. Resolve: the timeline clip's name (else %{resolve:Source Name}). Fusion
    Studio: the composition's name without .comp and without a _v### tag, as the pre-render scripts
    do. Falls back to the node's name."""
    if is_resolve:
        clip = timeline_clip_name(fusion) if fusion is not None else ""
        if clip:
            return safe_name(clip)
        try:
            mapped = comp.MapPath("%{resolve:Source Name}")
        except Exception:
            mapped = ""
        if mapped and "%{" not in mapped and ":" not in mapped:
            return safe_name(mapped)
    else:
        try:
            name = comp.GetAttrs()["COMPS_Name"] or ""
        except Exception:
            name = ""
        name = re.sub(r"\.comp$", "", name)
        name = re.sub(r"_v\d+$", "", name)
        if name:
            return safe_name(name)
    return safe_name(tool.Name) if tool is not None else "frame"


def loader_clip_path(comp, path):
    """ProjectMedia:/... instead of the real path, so the Loader follows the project."""
    try:
        clip = comp.ReverseMapPath(path) or path
        if clip[:13].lower() == "projectmedia:":
            clip = "ProjectMedia:" + clip[13:]
        return clip
    except Exception:
        return path
