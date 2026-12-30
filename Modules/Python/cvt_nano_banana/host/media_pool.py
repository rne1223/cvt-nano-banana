"""Resolve's media pool."""

import os
import re

from .session import get_resolve, host_is_resolve

PARENT_BIN = "FINISHING"     # the media pool: FINISHING (if there is one) > VFX > Nano Banana
VFX_BIN = "VFX"
IMAGES_BIN = "Nano Banana"


def parent_bin_name(names):
    """The top-level bin to hold the VFX bin: the first whose name has the word FINISHING (05 FINISHING),
    or None. The same rule as Fusion Handles Timeline and Render Plus, so all share one VFX bin."""
    for name in names:
        if re.search(r"(^|[^A-Za-z])%s([^A-Za-z]|$)" % PARENT_BIN, name or "", re.IGNORECASE):
            return name
    return None


def pool_bin(media_pool):
    """(folder, path text) of the Nano Banana bin inside the VFX bin, each made if needed."""
    root = media_pool.GetRootFolder()
    parent_name = parent_bin_name([f.GetName() for f in root.GetSubFolderList() or []])
    folder, path = root, []
    for name in ([parent_name] if parent_name else []) + [VFX_BIN, IMAGES_BIN]:
        child = next((f for f in folder.GetSubFolderList() or [] if f.GetName() == name), None)
        child = child or media_pool.AddSubFolder(folder, name)
        if not child:
            raise RuntimeError("the %s bin could not be made" % name)
        folder = child
        path.append(name)
    return folder, " > ".join(path)


# How a Nano Banana picture (sRGB) is tagged in the media pool of a color-managed project (v3.33):
# choices tried in turn, each a list of (clip property, value), kept only when Resolve reads it back.
SRGB_TAGS = {
    # Inverse Display D65 > Inverse sRGB Piecewise in the menu: the picture looks as Gemini made it (v3.34,
    # Chadwick's choice; v3.33 used sRGB (Texture) - CSC).
    "aces": [[("IDT", "Inverse sRGB Piecewise")]],
    "rcm": [[("Input Color Space", "sRGB")],
            [("Input Color Space", "Rec.709"), ("Input Gamma", "sRGB")]],
}


def color_mode(text):
    """"aces", "rcm" (DaVinci color managed) or None, from the project's colorScienceMode."""
    mode = (text or "").lower()
    if mode.startswith("aces"):
        return "aces"
    if "colormanaged" in mode:
        return "rcm"
    return None


def tag_srgb(clip, mode):
    """Tag a media pool clip as sRGB for color management `mode`. Returns True when a choice stuck."""
    for choice in SRGB_TAGS.get(mode, []):
        try:
            if all(clip.SetClipProperty(key, value) and clip.GetClipProperty(key) == value
                   for key, value in choice):
                return True
        except Exception:
            pass
    return False


def add_to_media_pool(fusion, paths):
    """Resolve only: import the saved images into the Nano Banana bin, so an editor can browse them on
    the Edit page. Returns (what to add to the result text, problem). Never stops the job: the images
    are already saved and in the comp."""
    if not paths or not host_is_resolve(fusion):
        return "", ""
    media_pool = current = None
    try:
        project = get_resolve().GetProjectManager().GetCurrentProject()
        media_pool = project.GetMediaPool()
        mode = color_mode(project.GetSetting("colorScienceMode"))
        current = media_pool.GetCurrentFolder()
        folder, where = pool_bin(media_pool)
        there = {clip.GetClipProperty("File Path") for clip in folder.GetClipList() or []}
        wanted = [p for p in paths if p not in there]
        media_pool.SetCurrentFolder(folder)
        # One at a time, so Resolve never reads the names as an image sequence.
        failed, untagged = [], []
        for p in wanted:
            clips = media_pool.ImportMedia([p])
            if not clips:
                failed.append(os.path.basename(p))
            elif mode and not tag_srgb(clips[0], mode):  # color managed: the pictures are sRGB
                untagged.append(os.path.basename(p))
        if failed:
            return "", "not added to the media pool: %s" % ", ".join(failed)
        if untagged:
            return (" Also in the media pool bin %s." % where,
                    "could not tag as sRGB in the media pool (set it in Clip Attributes): %s" % ", ".join(untagged))
        return " Also in the media pool bin %s%s." % (where, " (tagged sRGB)" if mode and wanted else ""), ""
    except Exception as e:
        return "", "could not add the images to the media pool: %s" % e
    finally:
        try:
            if current:
                media_pool.SetCurrentFolder(current)
        except Exception:
            pass
