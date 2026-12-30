"""Rendering frames, masks and references with temporary nodes."""

import glob
import math
import os

from ..imaging import (
    MASK_PAD, alpha_rows_kind, crop_box, mask_bounds, masked_area_is_black, nearest_aspect,
    png_first_channel)
from ..platform.desktop import dismiss_render_dialog
from ..providers.gemini import MAX_INLINE_BYTES

TEMP_SAVER_NAME = "CVT_NB_TempSaver"
TEMP_FLATTEN_NAME = "CVT_NB_TempFlatten"
TEMP_MASK_NAME = "CVT_NB_TempMask"
TEMP_CROP_NAME = "CVT_NB_TempCrop"
MASK_PROBE_WIDTH = 384                   # the mask is rendered this wide to find where it is


def deselect_all(comp):
    """Nothing selected, so a tool added now is not wired (or merged) into the selected one."""
    try:
        comp.CurrentFrame.FlowView.Select()
    except Exception:
        pass


def render_node_frame(comp, frame, out_base, tool=None, formats=None):
    """Render `tool` (default: the active node) at `frame` with a temporary Saver. Returns
    (path or None, mime, error).

    The Saver adds its own frame number to the name, so the file is found again with a glob."""
    tool = tool or comp.ActiveTool
    if tool is None:
        return None, None, "Click the node whose output you want to edit first."
    if out_base[-1:].isdigit():  # the Saver would take "ref2" as frame 2 and write ref1007 instead
        out_base += "_"

    # The render below sets the render range to the one frame: remember it, put it back after.
    try:
        attrs = comp.GetAttrs()
        old_range = (attrs.get("COMPN_RenderStart"), attrs.get("COMPN_RenderEnd"))
    except Exception:
        old_range = (None, None)

    # Switch off the other Savers for this one render, then put them back.
    others = []
    try:
        for other in (comp.GetToolList(False, "Saver") or {}).values():
            try:
                others.append((other, other.GetAttrs("TOOLB_PassThrough")))
            except Exception:
                pass
    except Exception:
        pass

    deselect_all(comp)
    comp.Lock()  # stops Fusion Studio opening a Save File browser for the new Saver
    try:
        saver = comp.AddTool("Saver", *OUT_OF_VIEW)
    finally:
        comp.Unlock()
    if saver is None:
        return None, None, "Could not add a Saver to the comp."
    flat = None
    try:
        try:
            saver.SetAttrs({"TOOLS_Name": TEMP_SAVER_NAME})
        except Exception:
            pass
        # Gemini cannot use an alpha, so the frame is sent flattened onto black (the black is what an
        # outpaint fills). A temporary Channel Booleans sets the alpha to white.
        deselect_all(comp)
        comp.Lock()
        try:
            flat = comp.AddTool("ChannelBoolean", *OUT_OF_VIEW)
        finally:
            comp.Unlock()
        if flat is not None:
            try:
                flat.SetAttrs({"TOOLS_Name": TEMP_FLATTEN_NAME})
                flat.SetInput("ToRed", 5, 0)
                flat.SetInput("ToGreen", 6, 0)
                flat.SetInput("ToBlue", 7, 0)
                flat.SetInput("ToAlpha", 16, 0)
                flat.ConnectInput("Background", tool)
            except Exception:
                try:
                    flat.Delete()
                except Exception:
                    pass
                flat = None
        saver.ConnectInput("Input", flat if flat is not None else tool)
        for other, _ in others:
            if other is not saver:
                other.SetAttrs({"TOOLB_PassThrough": True})
        for ext, mime in (formats or ((".png", "image/png"), (".jpg", "image/jpeg"))):
            for stale in glob.glob(out_base + "*"):
                try:
                    os.remove(stale)
                except OSError:
                    pass
            comp.Lock()
            try:
                saver.SetInput("Clip", out_base + ext, 0)
            finally:
                comp.Unlock()
            comp.Render({"Start": frame, "End": frame, "Wait": True, "Quiet": True, "ShowProgress": False})
            dismiss_render_dialog(None, comp, tries=5)  # close its Render completed box at once
            found = sorted(glob.glob(out_base + "*" + ext))
            if not found:
                return None, None, "The Saver did not write a frame."
            if os.path.getsize(found[0]) <= MAX_INLINE_BYTES:
                return found[0], mime, ""
        return None, None, "The frame is too large to send. Lower the comp resolution (or use Proxy)."
    finally:
        if old_range[0] is not None and old_range[1] is not None:
            try:
                comp.SetAttrs({"COMPN_RenderStart": old_range[0], "COMPN_RenderEnd": old_range[1]})
            except Exception:
                pass
        for other, was in others:
            if other is not saver:
                try:
                    other.SetAttrs({"TOOLB_PassThrough": bool(was)})
                except Exception:
                    pass
        try:
            saver.Delete()
        except Exception:
            pass
        try:
            if flat is not None:
                flat.Delete()
        except Exception:
            pass


def is_mask_tool(tool):
    """True for Fusion's mask nodes (Polygon, B-Spline, Ellipse, Rectangle, Magic Mask ...)."""
    try:
        reg = tool.GetAttrs("TOOLS_RegID") or ""
    except Exception:
        return False
    return reg.endswith("Mask") or "magicmask" in reg.lower()


def tool_image_size(comp, tool, frame):
    """(width, height) of a node's output at `frame`, else the comp's frame format, else None."""
    try:
        img = tool.FindMainOutput(1).GetValue(frame)
        if img and img.Width and img.Height:
            return int(img.Width), int(img.Height)
    except Exception:
        pass
    try:
        w = comp.GetPrefs("Comp.FrameFormat.Width")
        h = comp.GetPrefs("Comp.FrameFormat.Height")
        if w and h:
            return int(w), int(h)
    except Exception:
        pass
    return None


OUT_OF_VIEW = (-5000, -5000)  # where temporary nodes go: far outside the nodes, so they are not seen


                               # (-32768, -32768 lets Fusion place them beside the selection)


def _temp_tool(comp, reg_id, name):
    deselect_all(comp)
    comp.Lock()
    try:
        tool = comp.AddTool(reg_id, *OUT_OF_VIEW)
    finally:
        comp.Unlock()
    if tool is not None:
        try:
            tool.SetAttrs({"TOOLS_Name": name})
        except Exception:
            pass
    return tool


def _delete(*tools):
    for tool in tools:
        try:
            if tool is not None:
                tool.Delete()
        except Exception:
            pass


def render_masked_frame(comp, frame, plate, mask, work_dir, base):
    """Render the plate and the mask (white on black) cropped around the mask.

    Returns (plate_bytes, plate_mime, mask_bytes, geometry, aspect, error): geometry is
    (x_offset, y_offset, crop_w, crop_h, plate_w, plate_h) with Fusion's offsets (y from the bottom)."""
    size = tool_image_size(comp, plate, frame)
    if not size:
        return None, None, None, None, None, "Could not read the size of node '%s'." % plate.Name
    plate_w, plate_h = size
    paint = crop = None
    try:
        # The mask as a white Background seen through it: white where the mask is, black elsewhere.
        paint = _temp_tool(comp, "Background", TEMP_MASK_NAME)
        if paint is None:
            return None, None, None, None, None, "Could not add a Background node for the mask."
        paint.SetInput("UseFrameFormatSettings", 0, 0)
        for channel in ("TopLeftRed", "TopLeftGreen", "TopLeftBlue", "TopLeftAlpha"):
            paint.SetInput(channel, 1.0, 0)
        paint.ConnectInput("EffectMask", mask)

        # 1. A small render of the mask, to find where it is (made at full size, then shrunk: Fusion does
        # not scale a picture or Magic Mask used as a mask).
        probe_h = max(1, int(round(MASK_PROBE_WIDTH * plate_h / float(plate_w))))
        paint.SetInput("Width", plate_w, 0)
        paint.SetInput("Height", plate_h, 0)
        small = shrink_to(comp, paint, MASK_PROBE_WIDTH, probe_h)
        try:
            path, _, error = render_node_frame(comp, frame, os.path.join(work_dir, base + "_probe"), small)
        finally:
            _delete(small)
        if not path:
            return None, None, None, None, None, "Could not render the mask: %s" % error
        with open(path, "rb") as f:
            pw, ph, rows = png_first_channel(f.read())
        bounds = mask_bounds(pw, ph, rows)
        if not bounds:
            return None, None, None, None, None, ("The mask '%s' is empty on this frame." % mask.Name)
        sx, sy = plate_w / float(pw), plate_h / float(ph)
        bounds = (max(0, int(bounds[0] * sx) - 2), max(0, int(bounds[1] * sy) - 2),
                  min(plate_w, int(math.ceil(bounds[2] * sx)) + 2),
                  min(plate_h, int(math.ceil(bounds[3] * sy)) + 2))
        (cx, cy, cw, ch), aspect = crop_box(plate_w, plate_h, bounds)
        y_offset = plate_h - (cy + ch)  # Fusion counts from the bottom

        # 2. The plate and the full-size mask, both through the same temporary Crop.
        crop = _temp_tool(comp, "Crop", TEMP_CROP_NAME)
        if crop is None:
            return None, None, None, None, None, "Could not add a Crop node."
        crop.SetInput("KeepCentered", 0, 0)
        crop.SetInput("XOffset", cx, 0)
        crop.SetInput("YOffset", y_offset, 0)
        crop.SetInput("XSize", cw, 0)
        crop.SetInput("YSize", ch, 0)
        results = []
        for source, tag in ((plate, "_plate"), (paint, "_mask")):
            crop.ConnectInput("Input", source)
            path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, base + tag), crop)
            if not path:
                return None, None, None, None, None, "Could not render the %s: %s" % (tag[1:], error)
            with open(path, "rb") as f:
                results.append((f.read(), mime))
        (plate_bytes, plate_mime), (mask_bytes, _) = results
        return (plate_bytes, plate_mime, mask_bytes, (cx, y_offset, cw, ch, plate_w, plate_h),
                aspect, "")
    except ValueError as e:
        return None, None, None, None, None, "Could not read the mask render: %s" % e
    finally:
        _delete(crop, paint)


def paint_mask(comp, output, size):
    """A temporary white Background of `size` seen through `output`: the mask (or the picture's alpha) as
    white on black. Channel Booleans cannot read a mask node: it has no alpha channel. Use the mask's own
    size unless it is a mask node, as Fusion does not scale a picture used as a mask."""
    paint = _temp_tool(comp, "Background", TEMP_MASK_NAME + "Paint")
    paint.SetInput("UseFrameFormatSettings", 0, 0)
    paint.SetInput("Width", size[0], 0)
    paint.SetInput("Height", size[1], 0)
    for channel in ("TopLeftRed", "TopLeftGreen", "TopLeftBlue", "TopLeftAlpha"):
        paint.SetInput(channel, 1.0, 0)
    paint.ConnectInput("EffectMask", output)
    return paint


def paint_red(comp, output):
    """A temporary Channel Booleans showing the red channel of a black-and-white picture."""
    tool = _temp_tool(comp, "ChannelBoolean", TEMP_MASK_NAME + "Layer")
    for channel in ("ToRed", "ToGreen", "ToBlue"):
        tool.SetInput(channel, RED_BG, 0)
    tool.SetInput("ToAlpha", WHITE, 0)
    tool.ConnectInput("Background", output)
    return tool


def shrink_to(comp, tool, width, height):
    shrink = _temp_tool(comp, "BetterResize", TEMP_MASK_NAME + "Probe")
    shrink.SetInput("UseFrameFormatSettings", 0, 0)
    shrink.SetInput("Width", width, 0)
    shrink.SetInput("Height", height, 0)
    shrink.ConnectInput("Input", tool)
    return shrink


def layer_mask_kind(comp, frame, output, work_dir, base):
    """Where the mask is in a Layer Mask: ("alpha" or "red", "") or (None, error). Mask nodes and cutouts
    carry it in the alpha; a plain black-and-white picture (white alpha) carries it in red."""
    size = output_size(comp, output, frame)
    if not size:
        return None, "its size could not be read"
    for name in ("alpha", "red"):
        paint = shrink = None
        try:
            paint = paint_mask(comp, output, size) if name == "alpha" else paint_red(comp, output)
            shrink = shrink_to(comp, paint, MASK_PROBE_WIDTH,
                               max(1, int(round(MASK_PROBE_WIDTH * size[1] / float(size[0])))))
            path, _, error = render_node_frame(comp, frame, os.path.join(work_dir, base + "_" + name), shrink)
            if not path:
                return None, error
            with open(path, "rb") as f:
                kind = alpha_rows_kind(*png_first_channel(f.read()))
        except ValueError as e:
            return None, str(e)
        finally:
            _delete(shrink, paint)
        if kind == "mask":
            return name, ""
        if kind == "empty":
            return None, "it is empty (black) on this frame"
    return None, "it is white everywhere"


def render_layer_inputs(comp, frame, source, masks, work_dir, check=lambda n: None):
    """Render the whole frame and each mask for the Layers mode. `source` is a node or an output,
    `masks` [(number, label, output, kind)] (kind "alpha", "red" or None: find out). Returns
    (frame_bytes, mime, (width, height), [mask_png], error)."""
    size = output_size(comp, source, frame)
    if not size:
        return None, None, None, [], "Could not read the frame's size."
    path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, "frame"), source)
    if not path:
        return None, None, None, [], "Could not render the frame: %s" % error
    with open(path, "rb") as f:
        frame_bytes = f.read()
    pictures = []
    for number, label, output, kind in masks:
        check(number)
        if kind is None:
            kind, error = layer_mask_kind(comp, frame, output, work_dir, "mask%d" % number)
            if not kind:
                return None, None, None, [], "%s cannot be used: %s." % (label, error)
        matte = fit = None
        try:
            own = size if is_mask_tool(output.GetTool()) else (output_size(comp, output, frame) or size)
            matte = paint_mask(comp, output, own) if kind == "alpha" else paint_red(comp, output)
            target = matte
            if own != size:  # a mask must be the frame's size
                target = fit = shrink_to(comp, matte, size[0], size[1])
            path, _, error = render_node_frame(comp, frame, os.path.join(work_dir, "mask%d" % number), target,
                                               formats=((".png", "image/png"),))
            if not path:
                return None, None, None, [], "Could not render %s: %s" % (label, error)
            with open(path, "rb") as f:
                pictures.append(f.read())
        finally:
            _delete(fit, matte)
    return frame_bytes, mime, size, pictures, ""


def clear_folder(work_dir):
    for leftover in glob.glob(os.path.join(work_dir, "*")):
        try:
            os.remove(leftover)
        except OSError:
            pass
    try:
        os.rmdir(work_dir)
    except OSError:
        pass


REF_MAX = 2048                           # a reference is sent at most this many pixels wide or tall
ALPHA_FG, ALPHA_BG, WHITE = 3, 8, 16     # Channel Booleans choices (counted from 0)
RED_BG, GREEN_BG = 5, 6


def output_size(comp, output, frame):
    try:
        img = output.GetValue(frame)
        if img and img.Width and img.Height:
            return int(img.Width), int(img.Height)
    except Exception:
        pass
    try:
        return tool_image_size(comp, output.GetTool(), frame)
    except Exception:
        return None


def render_alpha_masked(comp, frame, source, work_dir, base, pad=MASK_PAD):
    """Render the node's Image input around the mask in its alpha.

    Returns (plate_bytes, mime, mask_bytes or None, geometry, aspect, error). geometry is
    (x_offset, y_offset, crop_w, crop_h, plate_w, plate_h) with Fusion's offsets (y from the bottom);
    with no mask in the alpha (white everywhere) it is the whole frame and mask_bytes is None."""
    size = output_size(comp, source, frame)
    if not size:
        return None, None, None, None, None, "Could not read the size of the Image input."
    plate_w, plate_h = size
    matte = probe = shrink = crop = None
    try:
        # The alpha as a black-and-white picture (alpha in red, green and blue, white alpha).
        matte = _temp_tool(comp, "ChannelBoolean", TEMP_MASK_NAME)
        if matte is None:
            return None, None, None, None, None, "Could not add a Channel Booleans node for the alpha."
        for channel in ("ToRed", "ToGreen", "ToBlue"):
            matte.SetInput(channel, ALPHA_BG, 0)
        matte.SetInput("ToAlpha", WHITE, 0)
        matte.ConnectInput("Background", source)

        # 1. A small render of the alpha (in red), with the picture's red and green (in green and
        # blue), to find the mask (or see there is none) and whether the masked area is black.
        probe = _temp_tool(comp, "ChannelBoolean", TEMP_MASK_NAME + "Colors")
        if probe is None:
            return None, None, None, None, None, "Could not add a Channel Booleans node for the alpha."
        probe.SetInput("ToRed", ALPHA_BG, 0)
        probe.SetInput("ToGreen", RED_BG, 0)
        probe.SetInput("ToBlue", GREEN_BG, 0)
        probe.SetInput("ToAlpha", WHITE, 0)
        probe.ConnectInput("Background", source)
        shrink = _temp_tool(comp, "BetterResize", TEMP_MASK_NAME + "Probe")
        probe_h = max(1, int(round(MASK_PROBE_WIDTH * plate_h / float(plate_w))))
        shrink.SetInput("UseFrameFormatSettings", 0, 0)
        shrink.SetInput("Width", MASK_PROBE_WIDTH, 0)
        shrink.SetInput("Height", probe_h, 0)
        shrink.ConnectInput("Input", probe)
        path, _, error = render_node_frame(comp, frame, os.path.join(work_dir, base + "_probe"), shrink)
        if not path:
            return None, None, None, None, None, "Could not render the alpha: %s" % error
        with open(path, "rb") as f:
            probe_png = f.read()
        pw, ph, rows = png_first_channel(probe_png)
        kind = alpha_rows_kind(pw, ph, rows)
        if kind == "empty":
            return None, None, None, None, None, (
                "The Image input's alpha is black everywhere on this frame. Put your mask in its "
                "alpha (white where Nano Banana may change things), or give it a white alpha to "
                "edit the whole frame.")
        if kind == "solid":
            path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, base + "_frame"),
                                                  source)
            if not path:
                return None, None, None, None, None, "Could not render the frame: %s" % error
            with open(path, "rb") as f:
                return f.read(), mime, None, (0, 0, plate_w, plate_h, plate_w, plate_h), \
                    nearest_aspect((plate_w, plate_h)), ""

        bounds = mask_bounds(pw, ph, rows)
        sx, sy = plate_w / float(pw), plate_h / float(ph)
        bounds = (max(0, int(bounds[0] * sx) - 2), max(0, int(bounds[1] * sy) - 2),
                  min(plate_w, int(math.ceil(bounds[2] * sx)) + 2),
                  min(plate_h, int(math.ceil(bounds[3] * sy)) + 2))
        (cx, cy, cw, ch), aspect = crop_box(plate_w, plate_h, bounds, pad=pad)
        y_offset = plate_h - (cy + ch)  # Fusion counts from the bottom

        # 2. The picture and the mask, both through the same temporary Crop.
        crop = _temp_tool(comp, "Crop", TEMP_CROP_NAME)
        if crop is None:
            return None, None, None, None, None, "Could not add a Crop node."
        crop.SetInput("KeepCentered", 0, 0)
        crop.SetInput("XOffset", cx, 0)
        crop.SetInput("YOffset", y_offset, 0)
        crop.SetInput("XSize", cw, 0)
        crop.SetInput("YSize", ch, 0)
        results = []
        for src, tag in ((source, "_plate"), (matte, "_mask")):
            crop.ConnectInput("Input", src)
            path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, base + tag), crop)
            if not path:
                return None, None, None, None, None, "Could not render the %s: %s" % (tag[1:], error)
            with open(path, "rb") as f:
                results.append((f.read(), mime))
        (plate_bytes, plate_mime), (mask_bytes, _) = results
        try:
            _, _, reds = png_first_channel(probe_png, 1)
            _, _, greens = png_first_channel(probe_png, 2)
            canvas = masked_area_is_black(rows, reds, greens)
        except ValueError:
            canvas = False
        return (plate_bytes, plate_mime, mask_bytes, (cx, y_offset, cw, ch, plate_w, plate_h),
                aspect, "", canvas)
    except ValueError as e:
        return None, None, None, None, None, "Could not read the alpha render: %s" % e
    finally:
        _delete(crop, shrink, probe, matte)


def render_reference(comp, frame, source, work_dir, base):
    """A reference input's picture (at most REF_MAX on its longer side, as a JPEG when it can be).
    Returns (bytes, mime, error)."""
    size = output_size(comp, source, frame)
    shrink = None
    try:
        target = source
        if size and max(size) > REF_MAX:
            scale = REF_MAX / float(max(size))
            shrink = _temp_tool(comp, "BetterResize", TEMP_MASK_NAME + "Ref")
            shrink.SetInput("UseFrameFormatSettings", 0, 0)
            shrink.SetInput("Width", max(1, int(round(size[0] * scale))), 0)
            shrink.SetInput("Height", max(1, int(round(size[1] * scale))), 0)
            shrink.ConnectInput("Input", source)
            target = shrink
        path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, base), target,
                                              formats=((".jpg", "image/jpeg"),))
        if not path:
            return None, None, error
        with open(path, "rb") as f:
            return f.read(), mime, ""
    finally:
        _delete(shrink)
