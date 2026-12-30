"""Names for files, nodes and layers."""

import glob
import os
import re


def name_stem(project, clip):
    """"NYC" and "sh010" -> NYC_sh010, so a file can always be traced to its project. Long names are cut,
    to stay clear of the path length some Windows apps can open (a job number is at the start, so it
    stays). The project is not added when the clip's name starts with it already; Fusion Studio has none."""
    def short(text, most):
        return text[:most].rstrip("._-") or text[:most]

    clip = safe_name(clip)
    project = safe_name(project) if (project or "").strip() else ""
    if not project or re.match(re.escape(project) + r"($|[._-])", clip, re.IGNORECASE):
        return short(clip, PROJECT_CHARS + CLIP_CHARS)
    return "%s_%s" % (short(project, PROJECT_CHARS), short(clip, CLIP_CHARS))


def file_base(clip, file_tag, kind, frame=None):
    """The start of every file name, so a folder sorts by project and shot: NYC_sh010_nb3_f1045_inpaint,
    or NYC_sh010_nb3_new for a new image. A letter (and a layer's name) follows. `clip` is name_stem's."""
    return "_".join([clip, file_tag] + (["f%04d" % frame] if frame is not None else []) + [kind])


PROJECT_CHARS, CLIP_CHARS = 30, 40  # the most of each kept in a file name


def safe_name(text):
    """Letters, digits, dot, dash and underscore only, so the name is safe as a file name."""
    cleaned = "".join(c if (c.isalnum() or c in "._-") else "_" for c in (text or ""))
    return cleaned.strip("_") or "project"


LAYER_NAME_STOPS = ("with", "in", "on", "at", "of", "by", "from", "and", "behind", "under", "near", "next",
                    "that", "which")


def layer_names(items):
    """A short name for each layer's file and nodes: background, cutout1_desk_chair ... Never ends in a
    digit (Fusion would read the file as one frame of a sequence)."""
    names = ["background"]
    for n, item in enumerate(items, 1):
        words = re.sub(r"[^a-z0-9]+", " ", item["text"].lower()).split()
        while words and words[0] in ("the", "a", "an"):
            words = words[1:]
        slug = ""
        for word in words:
            if slug and word in LAYER_NAME_STOPS:  # "front iMac with its stand" -> front_imac
                break
            if slug and len(slug) + len(word) > 23:
                break
            slug = (slug + "_" + word).strip("_")[:24]
        slug = slug or ("mask" if item["mask"] is not None else "item")
        if slug[-1].isdigit():
            slug += "_layer"
        names.append("cutout%d_%s" % (n, slug))
    return names


def extension_for(mime):
    return {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime, ".png")


def next_letters(out_dir, prefix, count):
    """The next `count` letters (A, B, ... Z, AA ...) not yet used by files named <prefix>_<letters>.*"""
    used = set()
    for path in glob.glob(os.path.join(glob.escape(out_dir), glob.escape(prefix) + "_*")):
        stem = os.path.splitext(os.path.basename(path))[0]
        tail = stem[len(prefix) + 1:].split("_")[0]  # a layer is <prefix>_<letters>_cutout1_<item>
        if tail.isalpha() and tail.isupper():
            used.add(tail)
    result, n = [], 0
    while len(result) < count:
        letters, m = "", n
        while True:
            letters = chr(ord("A") + m % 26) + letters
            m = m // 26 - 1
            if m < 0:
                break
        if letters not in used:
            result.append(letters)
        n += 1
    return result


MEDIA_EXTENSION = re.compile(r"\.(mp4|mov|mxf|m4v|avi|braw|r3d|ari|arx|crm|dng|exr|dpx|tif|tiff|"
                             r"png|jpg|jpeg|wav|comp|setting|drp)$", re.IGNORECASE)


def tool_name(kind, take):
    """A node's name: Fusion's tool type first (with its job, like Crop_Uncrop), then the take, as in
    LTX Inpaint Video: Loader_NB3_f1035_inpaint_B, Resize_NB3_f1035_inpaint_B. Merges keep Fusion's names."""
    return "%s_%s" % (kind, take)


def take_of(loader_name):
    """The take in a Loader's name: Loader_NB3_f1035_inpaint_B -> NB3_f1035_inpaint_B."""
    return loader_name[len("Loader_"):] if loader_name.startswith("Loader_") else loader_name
