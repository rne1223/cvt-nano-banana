"""The nodes in the comp: which are selected, the ones added for each result, and the Nano Banana node's own
parts and takes."""

import json
import os
import re

from ..common import SCRIPT_TITLE
from .render import ALPHA_BG, ALPHA_FG, deselect_all, is_mask_tool
from ..imaging import file_has_alpha
from ..naming import take_of, tool_name

ROW_GAP = 3  # grid units between rows of added nodes (a Loader's tile with its thumbnail is about 1.6 tall)
# v3.24: added nodes go left of the node and lower, each take a row flowing right toward it (CVT layout, as in
# LTX Inpaint Video): the first row 1.5 below the node, the last node of a row 2 left of it.
COL_GAP = 1.5     # grid units between the nodes of a row
PATCH_DROP = 1.5  # the first row, below the node
PATCH_LEFT = 2    # the last node of a row, left of the node
SOLID_LOW = 0.9  # with both checkboxes on, the original is used only where a layer is more solid than this
LAYER_MASKS = 4  # the node's Cutout Mask inputs (Layer Mask before v3.21)


def pick_nodes(comp):
    """(plate, mask) from the selection: the mask is a selected mask node (or, with exactly two
    nodes selected and neither a mask node, the one that is not active); the plate is the active
    node, or the other selected node. mask is None when only one node is selected."""
    try:
        selected = list((comp.GetToolList(True) or {}).values())
    except Exception:
        selected = []
    active = comp.ActiveTool
    if active is not None and all(t.Name != active.Name for t in selected):
        selected.append(active)
    if len(selected) < 2:
        return (selected[0] if selected else active), None
    masks = [t for t in selected if is_mask_tool(t)]
    others = [t for t in selected if not is_mask_tool(t)]
    if masks and others:
        plate = active if (active is not None and not is_mask_tool(active)) else others[0]
        mask = next((m for m in masks if active is None or m.Name != active.Name), masks[0])
        return plate, mask
    if len(selected) == 2 and active is not None:
        mask = next(t for t in selected if t.Name != active.Name)
        return active, mask
    return active or selected[0], None


def pick_layer_nodes(comp):
    """(plate, [mask nodes]) from the selection for the Layers mode: every selected mask node counts."""
    plate, mask = pick_nodes(comp)
    try:
        selected = list((comp.GetToolList(True) or {}).values())
    except Exception:
        selected = []
    masks = [t for t in selected if is_mask_tool(t)]
    if plate is not None and is_mask_tool(plate):
        plate = next((t for t in selected if not is_mask_tool(t)), None)
    if mask is not None and all(t.Name != mask.Name for t in masks):
        masks.append(mask)
    return plate, sorted((t for t in masks if plate is None or t.Name != plate.Name), key=lambda t: t.Name)


def patch_spot(comp, tool, rows, cols):
    """(x, y) of the first node of the first row for `rows` rows of up to `cols` nodes each, rows ROW_GAP
    apart, left of `tool` and lower: the rows end PATCH_LEFT left of it, the first PATCH_DROP below it. If
    anything is in that space (the main chain, an earlier take), the rows go further down until it is free.
    Nothing already in the comp is moved."""
    flow = comp.CurrentFrame.FlowView
    x, y = list(flow.GetPosTable(tool).values())[:2]
    taken = []
    for other in (comp.GetToolList(False) or {}).values():
        try:
            taken.append(list(flow.GetPosTable(other).values())[:2])
        except Exception:
            pass
    right = x - PATCH_LEFT
    first = right - COL_GAP * (max(1, cols) - 1)
    span = ROW_GAP * (max(1, rows) - 1)

    def busy(row):
        # A tile is about 1 wide and, with a thumbnail, about 1.6 tall (more when a long name wraps).
        # Keep a whole row gap clear above and below, so later takes sit as far apart as the rows of one.
        gap = ROW_GAP - 0.05
        return any(first - 1.05 < tx < right + 1.05 and row - gap < ty < row + span + gap for tx, ty in taken)

    row = y + PATCH_DROP
    while busy(row):
        row += 1
    return first, row


def repeat_still(comp, loader):
    """Make a Loader's one picture repeat on every frame of the comp. This is all the script ever does with
    time: freezing or retiming the plate is the artist's, before the node."""
    first, last = comp.GetAttrs("COMPN_GlobalStart"), comp.GetAttrs("COMPN_GlobalEnd")
    for name, value in (("Loop", 1), ("HoldFirstFrame", 0), ("HoldLastFrame", 0),
                        ("GlobalOut", last), ("GlobalIn", first), ("GlobalOut", last)):
        try:
            loader.SetInput(name, value, 0)
        except Exception:
            pass


def multiply_by_alpha(loader, on):
    """Multiply a PNG's color by its alpha once (`on`) or not at all. A Loader has two boxes for it and
    with both on it multiplies twice: "Multiply by Alpha" on the Format tab, which Fusion ticks by
    itself for a PNG, and "Post-Multiply by Alpha" on the Import tab. This uses the Format tab, and the
    Import tab only if the Format tab's box is not there. Call it after setting the Clip."""
    box = "Clip1.PNGFormat.PostMultiply"
    done = False
    try:
        loader.SetInput(box, 1 if on else 0, 0)
        done = bool(loader.GetInput(box, 0))
    except Exception:
        pass
    loader.SetInput("PostMultiplyByAlpha", 1 if on and not done else 0, 0)


def add_loader(comp, path, name, x, y, comment=""):
    """Add an unconnected Loader at (x, y), named Loader_<name>. Returns the Loader's name or "". A picture with an alpha is
    multiplied by it: Gemini's PNGs are straight, with leftover colour in their empty areas. `comment` (the
    prompt) goes in the Loader's Comments, on its Settings tab (v3.32)."""
    try:
        comp.CurrentFrame.FlowView.Select()  # nothing selected, or Fusion wires the new tool in
    except Exception:
        pass
    comp.Lock()  # stops Fusion opening a file browser for the new Loader
    try:
        loader = comp.AddTool("Loader", x, y)
        if loader is None:
            return ""
        if x != -32768:  # AddTool cuts half units toward zero (LTX Inpaint Video cvt1.13): put it in place
            comp.CurrentFrame.FlowView.SetPos(loader, x, y)
        # ProjectMedia:/... instead of the real /Volumes/... path, so the Loader follows the
        # project (a path outside the project media folder comes back unchanged).
        clip = path
        try:
            clip = comp.ReverseMapPath(path) or path
            if clip[:13].lower() == "projectmedia:":
                clip = "ProjectMedia:" + clip[13:]
        except Exception:
            clip = path
        loader.SetInput("Clip", clip, 0)
        if file_has_alpha(path):
            multiply_by_alpha(loader, True)
        repeat_still(comp, loader)
        if comment:
            try:
                loader.SetInput("Comments", comment, 0)
            except Exception:
                pass
        try:
            loader.SetAttrs({"TOOLS_Name": tool_name("Loader", name)})
        except Exception:
            pass
        name = loader.Name  # Fusion adds a number when the comp already has a node of that name
    finally:
        comp.Unlock()
    return name


def plate_size(comp, crop_tool, frame):
    """((width, height), where it came from) for the image that goes into a Crop node."""
    try:
        out = crop_tool.Input.GetConnectedOutput()
        img = out.GetValue(frame)
        for wname, hname in (("OriginalWidth", "OriginalHeight"), ("Width", "Height")):
            w, h = getattr(img, wname, None), getattr(img, hname, None)
            if w and h:
                return (int(w), int(h)), "the Crop node's input"
    except Exception:
        pass
    try:
        w = comp.GetPrefs("Comp.FrameFormat.Width")
        h = comp.GetPrefs("Comp.FrameFormat.Height")
        if w and h:
            return (int(w), int(h)), "the comp's frame format"
    except Exception:
        pass
    return None, ""


def uncrop_geometry(comp, tool, frame, sent):
    """For a Crop node that made the frame we sent: ((xoff, yoff, plate_w, plate_h, note), "") so a Crop
    with the negative offsets and the plate's size puts the pixels back, or (None, why not)."""
    try:
        is_crop = tool is not None and tool.GetAttrs("TOOLS_RegID") == "Crop"
    except Exception:
        is_crop = False
    if not is_crop:
        return None, "the selected node is not a Crop node, so no Uncrop was added"
    plate, source = plate_size(comp, tool, frame)
    if not plate:
        return None, "could not read the plate size, so no Uncrop was added"
    try:
        xo = float(tool.GetInput("XOffset", frame))
        yo = float(tool.GetInput("YOffset", frame))
        if tool.GetInput("KeepCentered", frame):
            xo = (plate[0] - sent[0]) / 2.0
            yo = (plate[1] - sent[1]) / 2.0
    except Exception:
        return None, "could not read the Crop node's offsets, so no Uncrop was added"
    return (-int(round(xo)), -int(round(yo)), plate[0], plate[1],
            "plate size %dx%d from %s" % (plate[0], plate[1], source)), ""


def _set_pos(comp, tool, x, y):
    try:
        comp.CurrentFrame.FlowView.SetPos(tool, x, y)
    except Exception:
        pass


def add_resize_uncrop(comp, loader_name, sent, uncrop, x, row, merge=None):
    """Resize (to the size that was sent) and, if `uncrop` is given, Crop (negative offsets, plate size)
    after a Loader, and, if `merge` is (plate, mask), a Merge of the result over the plate through the
    mask, left to right on the Loader's row (v3.24). Returns the names of the nodes added."""
    added = []
    take = take_of(loader_name)
    try:
        comp.CurrentFrame.FlowView.Select()
    except Exception:
        pass
    comp.Lock()
    try:
        loader = comp.FindTool(loader_name)
        previous = loader
        try:  # where the Loader really is, not where it was asked to go
            real = list(comp.CurrentFrame.FlowView.GetPosTable(loader).values())[:2]
            x, row = real[0], real[1]
        except Exception:
            pass
        resize = comp.AddTool("BetterResize", x + COL_GAP, row)
        if resize is not None:
            resize.SetAttrs({"TOOLS_Name": tool_name("Resize", take)})
            _set_pos(comp, resize, x + COL_GAP, row)
            resize.SetInput("UseFrameFormatSettings", 0, 0)
            resize.SetInput("Width", sent[0], 0)
            resize.SetInput("Height", sent[1], 0)
            resize.ConnectInput("Input", previous)
            added.append(resize.Name)
            previous = resize
        if uncrop and previous is not loader:
            crop = comp.AddTool("Crop", x + 2 * COL_GAP, row)
            if crop is not None:
                crop.SetAttrs({"TOOLS_Name": tool_name("Crop_Uncrop", take)})
                _set_pos(comp, crop, x + 2 * COL_GAP, row)
                crop.SetInput("KeepCentered", 0, 0)
                crop.SetInput("XSize", uncrop[2], 0)
                crop.SetInput("YSize", uncrop[3], 0)
                crop.SetInput("XOffset", uncrop[0], 0)
                crop.SetInput("YOffset", uncrop[1], 0)
                crop.ConnectInput("Input", previous)
                added.append(crop.Name)
                previous = crop
        if merge and uncrop and previous is not loader:
            plate, mask = merge
            node = comp.AddTool("Merge", x + 3 * COL_GAP, row)
            if node is not None:
                _set_pos(comp, node, x + 3 * COL_GAP, row)
                node.ConnectInput("Background", plate)
                node.ConnectInput("Foreground", previous)
                node.ConnectInput("EffectMask", mask)
                added.append(node.Name)
    except Exception as e:
        print("%s: could not add the Resize / Uncrop nodes: %s" % (SCRIPT_TITLE, e))
    finally:
        comp.Unlock()
    return added


def add_layer_stack(comp, anchor, saved, prefix, size, plate=None, shadows=False, comments=None):
    """Loader and Resize for each layer, one row per layer left of `anchor` and lower, flowing right into a
    column of Merges that stacks them (connected to nothing else; v3.24).
    With `plate` each cutout's picture comes from the plate, as it is, through the layer's alpha; with
    `shadows` too, only where the layer is solid, or the plate's ground would show in the soft shadow.
    Returns the names of the nodes added, the last Merge last."""
    made = []
    chain = 2 + ((2 if shadows else 1) if plate is not None else 0)  # Loader, Resize [, MatteControl, Dissolve]
    try:
        first, top = patch_spot(comp, anchor, len(saved), chain + 1)
    except Exception:
        first, top = 0, 0
    merge_x = first + COL_GAP * chain  # the Merges, one per row, in a column on the right
    comp.StartUndo("Nano Banana layers")
    try:
        below = None
        for n, (path, name, cutout) in enumerate(saved):
            row = top + ROW_GAP * n
            steps = 2 + ((2 if shadows else 1) if plate is not None and cutout else 0)
            # The first layer ends in the Merge column (it is the first Merge's background), the rest just
            # left of it, with their Merge in the column.
            lx = merge_x - COL_GAP * (steps - (1 if below is None else 0))
            text = comments[n] if comments and n < len(comments) else ""
            loader = add_loader(comp, path, "%s_%s" % (prefix, name), lx, row, text)
            if not loader:
                continue
            made.append(loader)
            made.extend(add_resize_uncrop(comp, loader, size, None, lx, row))
            layer = comp.FindTool(made[-1])
            if plate is not None and cutout:
                deselect_all(comp)
                matte = comp.AddTool("MatteControl", lx + 2 * COL_GAP, row)
                if matte is not None:
                    matte.SetAttrs({"TOOLS_Name": tool_name("MatteControl", "%s_%s" % (prefix, name))})
                    _set_pos(comp, matte, lx + 2 * COL_GAP, row)
                    matte.SetInput("MatteCombine", 4, 0)       # Combine Alpha
                    matte.SetInput("CombineOp", 0, 0)          # Copy
                    matte.SetInput("PostMultiplyImage", 1, 0)
                    matte.ConnectInput("Background", plate)
                    matte.ConnectInput("Foreground", layer)
                    made.append(matte.Name)
                    deselect_all(comp)
                    solid = comp.AddTool("Dissolve", lx + 3 * COL_GAP, row) if shadows else None
                    if solid is not None:
                        solid.SetAttrs({"TOOLS_Name": tool_name("Dissolve_Solid", "%s_%s" % (prefix, name))})
                        _set_pos(comp, solid, lx + 3 * COL_GAP, row)
                        solid.ConnectInput("Background", layer)
                        solid.ConnectInput("Foreground", matte)
                        solid.SetInput("Mix", 1.0, 0)
                        solid.ConnectInput("EffectMask", layer)
                        solid.SetInput("MaskLow", SOLID_LOW, 0)
                        made.append(solid.Name)
                        matte = solid
                    layer = matte
            if below is None:
                below = layer
                continue
            deselect_all(comp)
            merge = comp.AddTool("Merge", merge_x, row)
            if merge is not None:
                _set_pos(comp, merge, merge_x, row)
                merge.ConnectInput("Background", below)
                merge.ConnectInput("Foreground", layer)
                made.append(merge.Name)
                below = merge
    except Exception as e:
        print("%s: could not add all the layer nodes: %s" % (SCRIPT_TITLE, e))
    finally:
        comp.EndUndo(True)
        deselect_all(comp)
    return made


TAKES_KEY = "cvt_nano_banana.takes"      # kept on the node: every image it has made (JSON)
TAKE_KEY = "cvt_nano_banana.take"        # the one it shows (0 = the first)


def node_part(children, prefix):
    """The node's own tool `prefix` (a second copy of the node names its tools prefix_1 ...)."""
    pattern = re.compile(r"^%s(_\d+)?$" % re.escape(prefix))
    for tool in children:
        if pattern.match(tool.Name or ""):
            return tool
    return None


def node_parts(node):
    try:
        children = list((node.GetChildrenList() or {}).values())
    except Exception:
        children = []
    optional = ["NB_Out"] + ["NB_Mask%d" % n for n in range(1, LAYER_MASKS + 1)]  # new in v3.03 and v3.15
    parts = {p: node_part(children, p) for p in optional + ["NB_In", "NB_Ref1", "NB_Ref2", "NB_Ref3", "NB_Loader", "NB_Resize", "NB_Uncrop", "NB_Alpha"]}
    missing = [p for p, t in parts.items() if t is None and p not in optional]
    return parts, missing


def upstream(router):
    """The output wired into one of the node's inputs (a PipeRouter), or None."""
    try:
        return router.Input.GetConnectedOutput()
    except Exception:
        return None


def read_takes(node):
    try:
        takes = json.loads(node.GetData(TAKES_KEY) or "[]")
    except (TypeError, ValueError):
        takes = []
    try:
        index = int(node.GetData(TAKE_KEY) or 0)
    except (TypeError, ValueError):
        index = 0
    return [t for t in takes if isinstance(t, dict)], index


def show_take(comp, node, parts, takes, index):
    """Point the node's Loader at take `index` and set its Resize and Uncrop to match."""
    take = takes[index]
    loader, resize, uncrop, alpha = parts["NB_Loader"], parts["NB_Resize"], parts["NB_Uncrop"], parts["NB_Alpha"]
    comp.Lock()  # stops Fusion opening a file browser for the Loader's new file
    try:
        loader.SetInput("Clip", take["clip"], 0)
        loader.SetInput("MissingFrames", 0, 0)  # Fail: a take whose file is gone must show as an error
        multiply_by_alpha(loader, bool(take.get("cutout")))
        repeat_still(comp, loader)
        resize.SetInput("UseFrameFormatSettings", 0, 0)
        resize.SetInput("Width", take["sent"][0], 0)
        resize.SetInput("Height", take["sent"][1], 0)
        uncrop.SetInput("KeepCentered", 0, 0)
        uncrop.SetInput("XSize", take["plate"][0], 0)
        uncrop.SetInput("YSize", take["plate"][1], 0)
        uncrop.SetInput("XOffset", -take["offset"][0], 0)
        uncrop.SetInput("YOffset", -take["offset"][1], 0)
        alpha.SetInput("ToAlpha", ALPHA_FG if take.get("alpha_from_input") else ALPHA_BG, 0)
        if parts.get("NB_Out") is not None:
            parts["NB_Out"].SetInput("Mix", 1.0, 0)  # the take, no longer the Image input passed through
    finally:
        comp.Unlock()
    node.SetData(TAKE_KEY, index)


def take_status(takes, index):
    take = takes[index]
    where = ("frame %d" % take["frame"]) if take.get("frame") is not None else "new image"
    return "Take %d of %d (%s): %s" % (index + 1, len(takes), where, take["file"])


def set_status(parts, text):
    try:
        parts["NB_Alpha"].SetInput("NBStatus", text, 0)
    except Exception:
        pass


def add_take_loaders(comp, node, saved, loader_model, new_image, frame, geo, prompt=""):
    """Each new take as its own row left of the node and lower (connected to nothing), a Loader with a Resize back to the
    size sent and, when a crop was sent, an Uncrop to the full plate: the same chain the script window
    adds. A new image is only the Loader, at the size it was generated. `saved` is [(path, letter)]. Returns the names of the nodes added."""
    if not saved:
        return []
    kind = "new" if new_image else None
    sent = (geo[2], geo[3])
    cropped = not new_image and (geo[0], geo[1], geo[2], geo[3]) != (0, 0, geo[4], geo[5])
    uncrop = (-geo[0], -geo[1], geo[4], geo[5], "") if cropped else None
    names = []
    try:
        x, row = patch_spot(comp, node, len(saved), 1 if new_image else 2 + bool(uncrop))
    except Exception:
        x, row = None, None
    for n, (path, letter) in enumerate(saved, 1):
        stem = os.path.splitext(os.path.basename(path))[0]
        if kind is None:  # <clip>_nb3_f1035_inpaint_B -> NB3_f1035_inpaint_B, as in the window
            parts = stem.split("_")
            tag = "%s_%s_%s" % (loader_model, parts[-3], parts[-2]) if len(parts) >= 4 else stem
        else:
            tag = "%s_new" % loader_model
        lx, lrow = (x, row + ROW_GAP * (n - 1)) if x is not None else (-32768, -32768)
        comp.StartUndo("Nano Banana take Loader")
        try:
            name = add_loader(comp, path, "%s_%s" % (tag, letter), lx, lrow, prompt)
            if name:
                names.append(name)
                try:
                    pos = list(comp.CurrentFrame.FlowView.GetPosTable(comp.FindTool(name)).values())[:2]
                    lx, lrow = pos[0], pos[1]
                except Exception:
                    pass
                if not new_image:
                    names.extend(add_resize_uncrop(comp, name, sent, uncrop, lx, lrow))
        finally:
            comp.EndUndo(True)
    return names
