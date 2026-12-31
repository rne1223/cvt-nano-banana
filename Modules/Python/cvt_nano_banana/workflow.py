"""The jobs: render, ask for images, save them and add them to the comp."""

import glob
import json
import os
import tempfile
import time

from .common import SCRIPT_TITLE
from .host.media_pool import add_to_media_pool
from .host.nodes import (
    LAYER_MASKS, ROW_GAP, TAKES_KEY, add_layer_stack, add_loader, add_resize_uncrop, add_take_loaders,
    patch_spot, pick_layer_nodes, pick_nodes, read_takes, show_take, take_status, uncrop_geometry, upstream)
from .host.paths import host_out_dir, loader_clip_path, source_name, unmapped
from .host.render import (
    clear_folder, layer_mask_kind, render_alpha_masked, render_layer_inputs, render_masked_frame,
    render_node_frame, render_reference)
from .host.session import host_is_resolve
from .imaging import MASK_PAD, image_size, nearest_aspect, png_has_alpha
from .naming import extension_for, file_base, layer_names, next_letters
from .platform.desktop import dismiss_render_dialog, dismiss_render_dialogs
from .prompts import (
    MASK_NOTE, MASK_TEMPLATE, OLD_WORDINGS, OUTPAINT_TEMPLATE, REFERENCE_NOTE_MANY, REFERENCE_NOTE_ONE,
    WORDINGS, layer_comments, layers_prompt, plan_layer_boxes, plan_layers)
from .providers.base import ImageRequest
from .providers.registry import MODELS, provider_for


def more_images_note(result):
    """A note when more images came back than the one that is kept, or ""."""
    count = len(result.images)
    return "" if count < 2 else ("%d images came back and only the first is kept; use Mode Layers to get "
                                 "them all." % count)


def save_layers(result, items, out_dir, base, letter):
    """Save every image of a Layers result. Returns ([(path, layer name, is cutout)], problems, note)."""
    images, note = result.images, result.note
    if result.no_image:
        return [], ["no layers came back: %s" % result.no_image], note
    names, saved, problems = layer_names(items), [], []
    if len(images) != len(names):
        problems.append("%d layers were asked for and %d came back, so check which is which" % (
            len(names), len(images)))
    for n, (data, mime) in enumerate(images):
        name = names[n] if n < len(names) else "cutout%d_extra" % n
        cutout = png_has_alpha(data)
        if n and not cutout:
            problems.append("%s came back without transparency" % name)
        path = os.path.join(out_dir, "%s_%s_%s%s" % (base, letter, name, extension_for(mime)))
        try:
            with open(path, "wb") as f:
                f.write(data)
        except OSError as e:
            problems.append("could not save %s: %s" % (name, e))
            continue
        saved.append((path, name, cutout))
    return saved, problems, note


def layers_message(sets, out_dir, frame, problems, notes, pool=""):
    """The result text: `sets` is [[(path, name, cutout)]], one list for each variation."""
    count = sum(len(s) for s in sets)
    message = "%d layers of frame %d in %s%s: %s. They are stacked with Merges, connected to nothing else." % (
        count, frame, out_dir, " (%d sets)" % len(sets) if len(sets) > 1 else "",
        ", ".join(name for _, name, _ in sets[0])) + pool
    if problems:
        message += " Problems: " + "; ".join(problems) + "."
    if notes:
        message += " Gemini said: " + notes[0]
    return message


def split_current_frame(fusion, comp, values, key, out_dir, is_resolve, progress):
    """The window's Layers mode: split the selected node's frame. Returns (ok, message)."""
    provider = provider_for(values["model"])
    if values["model"] != provider.layers_model:
        return False, "Only Nano Banana 3 makes layers: choose it under Model."
    plate, mask_tools = pick_layer_nodes(comp)
    if plate is None:
        return False, "Click the node whose frame you want to split first."
    numbers = list(range(1, len(mask_tools) + 1))
    items, error = plan_layer_boxes(values["layers"], numbers)
    if error:
        return False, error
    frame = int(round(comp.CurrentTime))
    file_tag, loader_tag = provider.tags(values["model"])
    base = file_base(source_name(comp, plate, is_resolve, fusion), file_tag, "layers", frame)
    progress(0.02, "Rendering the frame ...")
    work_dir = tempfile.mkdtemp(prefix="nb_layers_")
    try:
        frame_bytes, mime, size, masks, error = render_layer_inputs(
            comp, frame, plate.FindMainOutput(1),
            [(n, "Mask '%s'" % t.Name, t.FindMainOutput(1), None) for n, t in zip(numbers, mask_tools)], work_dir)
    finally:
        clear_folder(work_dir)
    _, dialog_problem = dismiss_render_dialogs(fusion, comp, tries=2)
    if error:
        return False, error
    ask, no_aspect = provider.request_size(values["size"], size)
    text = layers_prompt(items, numbers, bool(values.get("shadows")), values.get("background"))
    print("%s: layers prompt sent: %s" % (SCRIPT_TITLE, text))
    request = ImageRequest(values["model"], text, (frame_bytes, mime), [(m, "image/png") for m in masks],
                           size=ask, aspect=None if no_aspect else nearest_aspect(size))
    if provider.max_bytes and request.total_bytes() > provider.max_bytes:
        return False, "The frame and masks are too big to send together. Use fewer masks."
    count = max(1, min(3, int(values.get("variations", 1))))
    letters = next_letters(out_dir, base, count)
    sets, problems, notes = [], [], []
    for n in range(1, count + 1):
        started = time.time()

        def tick(n=n, started=started):
            waited = time.time() - started
            progress(0.05 + 0.9 * ((n - 1) + 1 - 1 / (1 + waited / 90.0)) / count,
                     "Set %d of %d: waiting for %s (%d s) ..." % (n, count, provider.name, waited))
            try:
                fusion.Wait(0.1)
            except Exception:
                time.sleep(0.1)

        result = provider.generate(key, request, tick)
        if result.error:
            problems.append("set %d: %s" % (n, result.error))
            continue
        saved, trouble, note = save_layers(result, items, out_dir, base, letters[n - 1])
        problems += ["set %s: %s" % (letters[n - 1], t) for t in trouble]
        if note:
            notes.append(note)
        if saved:
            sets.append(saved)
            add_layer_stack(comp, plate, saved, "%s_f%04d_%s" % (loader_tag, frame, letters[n - 1]), size,
                            plate.FindMainOutput(1) if values.get("plate_pixels") else None,
                            bool(values.get("shadows")), layer_comments(items, values.get("background")))
    _, late = dismiss_render_dialogs(fusion, comp, tries=3)
    progress(1.0, "Done.")
    if not sets:
        return False, "; ".join(problems) or "No layers came back."
    pool, trouble = add_to_media_pool(fusion, [path for one in sets for path, _, _ in one])
    problems += [trouble] if trouble else []
    values["_attention"] = bool(problems)
    message = layers_message(sets, out_dir, frame, problems, notes, pool)
    if provider.size_note(values["size"], size):
        message += " Note: " + provider.size_note(values["size"], size)
    if dialog_problem and late:
        message += " Fusion's Render completed box could not be closed: %s." % late
        values["_attention"] = True
    return True, message


def edit_current_frame(fusion, comp, values, progress=None):
    """Run the job the window asks for. Edit: render the selected node's current frame (cropped around
    the mask when a mask node is selected too), send it to Gemini with the prompt, save each result
    and add a Loader (with Resize, Uncrop and Merge). New: send only the prompt. Returns (ok, message)."""
    new_image = values.get("mode") == "new"
    prompt = (values["prompt"] or "").strip()
    wording = OLD_WORDINGS.get(values.get("wording", "fill"), values.get("wording", "fill"))
    provider = provider_for(values["model"])
    key = provider.key(values["key"])
    if provider.needs_key and not key:
        return False, "No Gemini API key. Paste one into the API key box."
    if comp is None:
        return False, "Open the Fusion page and a comp first."
    plate, mask = pick_nodes(comp)
    if new_image:
        mask = None
        if not prompt:
            return False, "Describe the image you want first."
    elif not prompt and wording == "none":
        return False, ("Type what you want changed first (Mode is \"Prompt only\"; with Mode "
                       "\"Fill mask\" a mask node, or an outpaint's black areas, need no prompt).")
    is_resolve = host_is_resolve(fusion)
    if not is_resolve:
        try:
            saved_file = comp.GetAttrs()["COMPS_FileName"] or ""
        except Exception:
            saved_file = ""
        if not saved_file:
            return False, "Save the comp first (comp:/ is the folder the comp is saved in)."

    out_dir, used = host_out_dir(fusion, comp, values["output_dir"], is_resolve)
    if unmapped(out_dir):
        return False, "Could not turn '%s' into a folder. Check the path name." % used
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        return False, "Could not make the output folder: %s" % e

    if not new_image and wording == "layers":
        return split_current_frame(fusion, comp, values, key, out_dir, is_resolve,
                                   progress or (lambda fraction, text: None))

    frame = int(round(comp.CurrentTime))
    tool = plate
    node = source_name(comp, tool, is_resolve, fusion)
    file_tag, loader_model = provider.tags(values["model"])
    if progress is None:
        progress = lambda fraction, text: None
    uncrop, uncrop_note, merge, extra, dialog_problem = None, "", None, [], ""

    if new_image:
        # 1. Nothing to render: the new image takes the comp's shape and stays at its own size.
        base = file_base(node, file_tag, "new")
        loader_tag = "%s_new" % loader_model
        source_note = "a new image from the prompt"
        try:
            fw = comp.GetPrefs("Comp.FrameFormat.Width")
            fh = comp.GetPrefs("Comp.FrameFormat.Height")
            sent_size = (int(fw), int(fh)) if fw and fh else None
        except Exception:
            sent_size = None
        aspect = nearest_aspect(sent_size, tolerance=1.0) if sent_size else None
        full_prompt = prompt
        frame_bytes, mime = None, None
    else:
        if tool is None:
            return False, "Click the node whose output you want to edit first."
        try:
            canvas_node = "outpaintcanvas" in (tool.Name or "").lower()
        except Exception:
            canvas_node = False
        # Fill mask with no mask node: an Outpaint Canvas node, or no prompt, fills the black areas.
        outpaint = wording == "fill" and mask is None and (canvas_node or not prompt)
        kind = ("outpaint" if outpaint else "inpaint" if mask is not None else "edit")
        base = file_base(node, file_tag, kind, frame)
        loader_tag = "%s_f%04d_%s" % (loader_model, frame, kind)
        progress(0.02, "Rendering the frame ...")
        work_dir = tempfile.mkdtemp(prefix="nb_")
        try:
            if mask is not None:
                # 1. The plate and the mask, cropped around the mask.
                source_note = "from node '%s' through mask '%s'" % (tool.Name, mask.Name)
                frame_bytes, mime, mask_bytes, geo, aspect, error = render_masked_frame(
                    comp, frame, tool, mask, work_dir, base)
                if error:
                    return False, error
                extra = [(mask_bytes, "image/png")]
                sent_size = (geo[2], geo[3])
                uncrop = (-geo[0], -geo[1], geo[4], geo[5],
                          "crop %dx%d at %d, %d of the %dx%d plate" % (geo[2], geo[3], geo[0], geo[1],
                                                                     geo[4], geo[5]))
                merge = (tool, mask)
                template = MASK_TEMPLATE if wording == "fill" else MASK_NOTE
            else:
                # 1. Render the frame to send.
                source_note = "from node '%s'" % tool.Name
                src_path, mime, error = render_node_frame(comp, frame, os.path.join(work_dir, base + "_source"))
                if not src_path:
                    return False, error or "Could not get the frame."
                with open(src_path, "rb") as f:
                    frame_bytes = f.read()
                sent_size = image_size(frame_bytes)
                if values.get("add_resize") and sent_size:
                    uncrop, uncrop_note = uncrop_geometry(comp, tool, frame, sent_size)
                aspect = nearest_aspect(sent_size) if sent_size else None
                template = (OUTPAINT_TEMPLATE if outpaint else
                            next((t for _, k, t in WORDINGS if k == wording), ""))
        finally:
            for leftover in glob.glob(os.path.join(work_dir, "*")):
                try:
                    os.remove(leftover)
                except OSError:
                    pass
            try:
                os.rmdir(work_dir)
            except OSError:
                pass
        progress(0.04, "Closing Fusion's Render completed box ...")
        _, dialog_problem = dismiss_render_dialog(fusion, comp, tries=2)
        full_prompt = (prompt.rstrip() + "\n\n" + template).strip() if template else prompt

    # 2 and 3. Ask Gemini once per variation, save each result and add a Loader for it.
    try:
        count = max(1, min(3, int(values.get("variations", 1))))
    except (TypeError, ValueError):
        count = 1
    print("%s: prompt sent (aspect ratio %s%s): %s" % (SCRIPT_TITLE, aspect or "left to %s" % provider.name,
                                                       ", with the mask" if extra else "",
                                                       full_prompt.replace("\n", " ")))
    size, no_aspect = provider.request_size(values["size"], sent_size)
    if no_aspect:
        aspect = None
    if size:
        print("%s: size asked for: %s" % (SCRIPT_TITLE, size))
    request = ImageRequest(values["model"], full_prompt, None if new_image else (frame_bytes, mime), extra,
                           size=size, aspect=aspect)
    stretch_note = size_note = ""
    saved, loaders, notes, problems, chain = [], [], [], [], []
    letters = next_letters(out_dir, base, count)
    resizing = bool(values.get("add_resize") and sent_size and not new_image)
    cols = 1 + (resizing + bool(uncrop) + bool(merge and uncrop) if resizing else 0)  # Loader [Resize Uncrop Merge]
    try:
        lx, lrow = patch_spot(comp, tool, count, cols) if tool is not None else (None, None)
    except Exception:
        lx, lrow = None, None
    for n in range(1, count + 1):
        started = time.time()

        def tick(n=n, started=started):
            waited = time.time() - started
            # Gemini does not report progress, so the bar creeps towards the end of each request.
            share = 1 - 1 / (1 + waited / 45.0)
            progress(0.05 + 0.9 * ((n - 1) + share) / count,
                     "Image %d of %d: waiting for %s (%d s) ..." % (n, count, provider.name, waited))
            try:
                fusion.Wait(0.1)
            except Exception:
                time.sleep(0.1)

        print("%s: sending %s to %s (variation %d of %d) ..."
              % (SCRIPT_TITLE, "the prompt" if new_image else "frame %d %s" % (frame, source_note),
                 values["model"], n, count))
        result = provider.generate(key, request, tick)
        if result.error:
            problems.append("variation %d: %s: %s" % (n, provider.name, result.error))
            continue
        if result.no_image:
            problems.append("variation %d: no image came back: %s" % (n, result.no_image))
            continue
        (image, out_mime), note = result.images[0], result.note
        returned = image_size(image)
        if new_image:
            size_note = size_note or provider.new_image_note(values["size"], sent_size, returned)
        elif returned and sent_size and not stretch_note:
            change = (returned[0] / float(returned[1])) / (sent_size[0] / float(sent_size[1])) - 1
            if abs(change) > 0.02:
                stretch_note = ("%s returned %dx%d, a different shape from the %dx%d %s, so the "
                                "Resize stretches it by about %d%%." % (
                                    provider.name, returned[0], returned[1], sent_size[0], sent_size[1],
                                    "sent", round(abs(change) * 100)))
        suffix = "_" + letters[n - 1]
        out_path = os.path.join(out_dir, base + suffix + extension_for(out_mime))
        try:
            with open(out_path, "wb") as f:
                f.write(image)
        except OSError as e:
            problems.append("variation %d: could not save the result: %s" % (n, e))
            continue
        saved.append(out_path)
        if note:
            notes.append(note)
        if more_images_note(result):
            problems.append(more_images_note(result))
        comp.StartUndo("Nano Banana edit")
        try:
            if lx is not None:
                loader_name = add_loader(comp, out_path, loader_tag + suffix, lx, lrow + ROW_GAP * (n - 1), prompt)
            else:
                loader_name = add_loader(comp, out_path, loader_tag + suffix, -32768, -32768, prompt)
        finally:
            comp.EndUndo(True)
        if loader_name:
            loaders.append(loader_name)
            if values.get("add_resize") and sent_size and not new_image:
                if lx is None:  # no node to sit beside: build the chain to the right of the Loader
                    try:
                        found = comp.FindTool(loader_name)
                        lpos = list(comp.CurrentFrame.FlowView.GetPosTable(found).values())[:2]
                        cx, crow = lpos[0], lpos[1]
                    except Exception:
                        cx, crow = 0, 0
                else:
                    cx, crow = lx, lrow + ROW_GAP * (n - 1)
                comp.StartUndo("Nano Banana resize")
                try:
                    chain.extend(add_resize_uncrop(comp, loader_name, sent_size, uncrop, cx, crow, merge))
                finally:
                    comp.EndUndo(True)

    try:
        comp.SetActiveTool()
    except Exception:
        pass
    if not new_image:
        progress(0.99, "Checking for Fusion's Render completed box ...")
        clicked, late_problem = dismiss_render_dialog(fusion, comp, tries=3)
        if clicked:
            dialog_problem = ""
        elif dialog_problem:
            dialog_problem = late_problem or dialog_problem
    progress(1.0, "Done.")
    if not saved:
        return False, "; ".join(problems) or "No image came back."
    if new_image:
        message = "Saved %d new image%s in %s" % (len(saved), "" if len(saved) == 1 else "s", out_dir)
    else:
        message = "Saved %d image%s in %s (frame %d, %s)" % (
            len(saved), "" if len(saved) == 1 else "s", out_dir, frame, source_note)
    pool, trouble = add_to_media_pool(fusion, saved)
    problems += [trouble] if trouble else []
    if loaders:
        message += " and added the Loader%s %s." % ("" if len(loaders) == 1 else "s", ", ".join(loaders))
    else:
        message += ". Add them with a Loader by hand (adding the Loader failed)."
    if chain:
        message += " Each one has a Resize to %dx%d" % sent_size
        if uncrop and merge:
            message += ", an Uncrop and a Merge over '%s' through the mask '%s' (%s)." % (
                merge[0].Name, merge[1].Name, uncrop[4])
        elif uncrop:
            message += " and an Uncrop to %dx%d (%s)." % (uncrop[2], uncrop[3], uncrop[4])
        else:
            message += " (%s)." % uncrop_note if uncrop_note else "."
    message += pool
    if stretch_note:
        message += " Note: " + stretch_note
    if size_note:
        message += " " + size_note
    if not new_image and provider.size_note(values["size"], sent_size):
        message += " Note: " + provider.size_note(values["size"], sent_size)
    if problems:
        message += " Problems: " + "; ".join(problems) + "."
    if dialog_problem:
        message += " Fusion's Render completed box could not be closed: %s." % dialog_problem
    if notes:
        message += " %s said: %s" % (provider.name, notes[0])
    # Something worth reading keeps the window open even when it is set to close itself.
    values["_attention"] = bool(problems or dialog_problem or stretch_note)
    return True, message


class Cancelled(Exception):
    pass


def node_layers(fusion, comp, node, parts, values, progress, cancelled, key, out_dir, base, loader_tag, frame,
                source, has_refs):
    """Generate in the Layers mode, for node_generate (a generator like it). The masks are the Cutout Mask
    inputs; with none, and no prompt, the mask in the Image input's alpha."""
    model = values["model"]
    provider = provider_for(model)
    if model != provider.layers_model:
        return False, "Only Nano Banana 3 makes layers: choose it under Model."
    masks = []
    for n in range(1, LAYER_MASKS + 1):
        output = upstream(parts["NB_Mask%d" % n]) if parts.get("NB_Mask%d" % n) is not None else None
        if output is not None:
            masks.append((n, "Cutout Mask %d" % n, output, None))
    boxes, numbers = values.get("layers"), [m[0] for m in masks]
    items, error = (plan_layers(values["prompt"], numbers) if boxes is None else
                    plan_layer_boxes(boxes, numbers))  # before anything is rendered
    typed = (values["prompt"] or "").strip() if boxes is None else "".join(boxes).strip()
    work_dir = tempfile.mkdtemp(prefix="nb_node_")

    def check(number):
        if cancelled():
            raise Cancelled()
        progress(0.04, "Rendering the masks ...")

    try:
        if error:
            # No line and no Cutout Mask: the mask in the Image input's alpha is enough for one layer.
            progress(0.02, "Looking for a mask in the Image input ...")
            if masks or typed or \
                    layer_mask_kind(comp, frame, source, work_dir, "image")[0] != "alpha":
                if values["background"].strip() and not typed:
                    error = ("Say in Cutout 1 who or what stays in front of the new background, for example "
                             "\"the woman\".")
                return False, error
            masks = [(1, "The Image input's alpha", source, "alpha")]
            items, error = plan_layer_boxes([""], [1])
        progress(0.03, "Rendering the Image input ...")
        frame_bytes, mime, size, pictures, error = render_layer_inputs(comp, frame, source, masks, work_dir, check)
    finally:
        clear_folder(work_dir)
        dismiss_render_dialogs(fusion, comp, tries=2)
    if error:
        return False, error
    ask, no_aspect = provider.request_size(values["size"], size)
    text = layers_prompt(items, [m[0] for m in masks], values.get("shadows"), values.get("background"))
    print("%s node %s: layers prompt sent: %s" % (SCRIPT_TITLE, node.Name, text))
    request = ImageRequest(model, text, (frame_bytes, mime), [(p, "image/png") for p in pictures],
                           size=ask, aspect=None if no_aspect else nearest_aspect(size))
    if provider.max_bytes and request.total_bytes() > provider.max_bytes:
        return False, "The picture and masks are too big to send together. Use fewer masks."
    count = values["variations"]
    replies = yield (provider, key, request, count)
    letters = next_letters(out_dir, base, count)
    takes, _ = read_takes(node)
    first, sets, problems, notes = len(takes), [], [], []
    for letter, result in zip(letters, replies):
        if result.error:
            problems.append("set %s: %s" % (letter, result.error))
            continue
        saved, trouble, note = save_layers(result, items, out_dir, base, letter)
        problems += ["set %s: %s" % (letter, t) for t in trouble]
        if note:
            notes.append(note)
        if not saved:
            continue
        sets.append(saved)
        for path, _, cutout in saved:  # Previous and Next step through the layers too
            takes.append({"clip": loader_clip_path(comp, path), "file": os.path.basename(path), "frame": frame,
                          "sent": list(size), "plate": list(size), "offset": [0, 0],
                          "alpha_from_input": False, "cutout": cutout, "model": model})
        add_layer_stack(comp, node, saved, "%s_f%04d_%s" % (loader_tag, frame, letter), size,
                        source if values.get("plate_pixels") else None, bool(values.get("shadows")),
                        layer_comments(items, values.get("background")))
    if not sets:
        if problems and all("cancel" in p for p in problems):
            return False, "Cancelled: nothing was changed."
        return False, "; ".join(problems) or "No layers came back."
    node.SetData(TAKES_KEY, json.dumps(takes))
    comp.StartUndo("Nano Banana node")
    try:
        show_take(comp, node, parts, takes, first)
    finally:
        comp.EndUndo(True)
    pool, trouble = add_to_media_pool(fusion, [path for one in sets for path, _, _ in one])
    problems += [trouble] if trouble else []
    message = "%s. %s Previous and Next show each layer." % (
        take_status(takes, first), layers_message(sets, out_dir, frame, problems, notes, pool))
    if provider.size_note(values["size"], size):
        message += " " + provider.size_note(values["size"], size)
    if has_refs:
        message += " The Reference images are not used in Mode Layers."
    return True, message


def node_generate(fusion, comp, node, parts, values, progress, cancelled):
    """Generate for the node. A generator: it yields (provider, key, request, count) once, when
    the requests are to be sent, and is sent back the list of ImageResults that came back, so the
    window can send them on a thread and keep its Cancel button working. Returns (ok, message)."""
    model = values["model"]
    provider = provider_for(model)
    model_label = next(label for label, mid in MODELS if mid == model)
    if values["size"] not in provider.sizes(model):
        allowed = ", ".join(s for s in provider.sizes(model) if s != "Default")
        return False, "%s does not make %s images: Size %s is only for %s. Choose Default or %s." % (
            model_label.split(" (")[0], values["size"], values["size"],
            " and ".join(label.split(" (")[0] for label, mid in MODELS if values["size"] in provider_for(mid).sizes(mid)),
            allowed)
    key = provider.key()
    if provider.needs_key and not key:
        return False, "No Gemini API key yet: click Generate and paste it in the window that opens."
    is_resolve = host_is_resolve(fusion)
    if not is_resolve and not (comp.GetAttrs("COMPS_FileName") or ""):
        return False, "Save the comp first (comp:/ is the folder the comp is saved in)."
    out_dir, used = host_out_dir(fusion, comp, values.get("output_dir"), is_resolve)
    if unmapped(out_dir):
        return False, "Could not turn '%s' into a folder." % used
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        return False, "Could not make the output folder: %s" % e

    prompt = (values["prompt"] or "").strip()
    wording = values["wording"]
    frame = int(round(comp.CurrentTime))
    source = upstream(parts["NB_In"])
    refs = [(n, upstream(parts["NB_Ref%d" % n])) for n in (1, 2, 3)]
    refs = [(n, out) for n, out in refs if out is not None]
    new_image = source is None
    if wording == "layers" and new_image:
        return False, "Connect the picture to split to Image first (Mode is Layers)."
    file_tag, loader_tag = provider.tags(model)
    clip = source_name(comp, node, is_resolve, fusion)
    if new_image and not prompt:
        return False, "Nothing is connected to Image, so this makes a new image: type a prompt first."

    if wording == "layers":
        result = yield from node_layers(fusion, comp, node, parts, values, progress, cancelled, key, out_dir,
                                        file_base(clip, file_tag, "layers", frame), loader_tag, frame, source,
                                        bool(refs))
        return result

    work_dir = tempfile.mkdtemp(prefix="nb_node_")
    mask_bytes = None
    outpaint = False
    try:
        if new_image:
            base = file_base(clip, file_tag, "new")
            try:
                plate = (int(comp.GetPrefs("Comp.FrameFormat.Width")),
                         int(comp.GetPrefs("Comp.FrameFormat.Height")))
            except (TypeError, ValueError):
                plate = None
            if not plate:
                return False, "Could not read the comp's frame size."
            geo = (0, 0, plate[0], plate[1], plate[0], plate[1])
            aspect = nearest_aspect(plate, tolerance=1.0)
            frame_bytes = mime = None
        else:
            progress(0.02, "Rendering the Image input ...")
            rendered = render_alpha_masked(comp, frame, source, work_dir, "image",
                                           pad=values.get("room", MASK_PAD))
            frame_bytes, mime, mask_bytes, geo, aspect, error = rendered[:6]
            if error:
                return False, error
            # Fill mask: black under the mask (the Outpaint Canvas) is an outpaint, else a removal.
            outpaint = wording == "fill" and bool(mask_bytes) and len(rendered) > 6 and rendered[6]
            kind = "outpaint" if outpaint else "inpaint" if mask_bytes else "edit"
            base = file_base(clip, file_tag, kind, frame)
            if not prompt and wording == "none":
                return False, "Type what you want changed first (Mode is \"Prompt only\")."
            if not prompt and not mask_bytes and wording == "fill":
                return False, ("The Image input's alpha is white everywhere, so there is no mask: type "
                               "what you want changed, or put a mask in the alpha.")
            if refs and not prompt:
                return False, "Say in the prompt what to take from the reference image%s." % (
                    "s" if len(refs) > 1 else "")
        ref_images = []
        for i, (n, out) in enumerate(refs):
            if cancelled():
                raise Cancelled()
            progress(0.03 + 0.01 * i, "Rendering Reference %d ..." % n)
            data, ref_mime, error = render_reference(comp, frame, out, work_dir, "ref%d" % n)
            if error:
                return False, "Could not render Reference %d: %s" % (n, error)
            ref_images.append((data, ref_mime))
    finally:
        for leftover in glob.glob(os.path.join(work_dir, "*")):
            try:
                os.remove(leftover)
            except OSError:
                pass
        try:
            os.rmdir(work_dir)
        except OSError:
            pass
    dialog_problem = ""
    if not new_image or ref_images:
        progress(0.05, "Closing Fusion's Render completed box ...")
        _, dialog_problem = dismiss_render_dialogs(fusion, comp, tries=2)

    # The wording added after the prompt, and the note naming each image.
    if new_image:
        template = ""
    elif mask_bytes:
        template = (OUTPAINT_TEMPLATE + "\n\n" + MASK_NOTE if outpaint else
                    MASK_TEMPLATE if wording == "fill" and not ref_images else MASK_NOTE)
    else:
        template = next((t for _, k, t in WORDINGS if k == wording), "")
    images = ([] if new_image else [(frame_bytes, mime)]) + ([(mask_bytes, "image/png")] if mask_bytes else [])
    if ref_images:
        first = len(images) + 1
        numbers = list(range(first, first + len(ref_images)))
        many = len(numbers) > 1
        if many:
            note = REFERENCE_NOTE_MANY % (", ".join(str(n) for n in numbers[:-1]), numbers[-1])
        else:
            note = REFERENCE_NOTE_ONE % numbers[0]
        template = (template + "\n\n" + note).strip() if template else note
    full_prompt = (prompt + "\n\n" + template).strip() if template else prompt
    size, no_aspect = provider.request_size(values["size"], (geo[2], geo[3]))
    if no_aspect:
        aspect = None
    request = ImageRequest(model, full_prompt, images[0] if images else None, images[1:], ref_images, size, aspect)
    total = request.total_bytes()
    if provider.max_bytes and total > provider.max_bytes:
        return False, ("The images add up to %.1f MB, more than %s takes (%d MB): use fewer or "
                       "smaller references." % (total / 1048576.0, provider.name, provider.max_bytes // 1048576))
    print("%s node %s: prompt sent (size %s, aspect %s, %d image%s): %s" % (
        SCRIPT_TITLE, node.Name, size or "default", aspect or "none", len(images) + len(ref_images),
        "" if len(images) + len(ref_images) == 1 else "s", full_prompt.replace("\n", " ")))

    count = values["variations"]
    replies = yield (provider, key, request, count)
    letters = next_letters(out_dir, base, count)
    takes, _ = read_takes(node)
    added, problems, notes, stretch, size_note, saved = [], [], [], "", "", []
    if len(replies) < count:
        problems.append("cancelled after %d of %d" % (len(replies), count))
    for n, result in enumerate(replies, 1):
        if result.error:
            problems.append("image %d: %s" % (n, result.error))
            continue
        if result.no_image:
            problems.append("image %d: no image came back: %s" % (n, result.no_image))
            continue
        (image, out_mime), note = result.images[0], result.note
        returned = image_size(image)
        if new_image:
            size_note = size_note or provider.new_image_note(values["size"], (geo[2], geo[3]), returned)
        elif returned and not stretch:
            change = (returned[0] / float(returned[1])) / (geo[2] / float(geo[3])) - 1
            if abs(change) > 0.02:
                stretch = ("%s returned %dx%d, a different shape from the %dx%d sent, so it is "
                           "stretched by about %d%%." % (provider.name, returned[0], returned[1], geo[2], geo[3],
                                                         round(abs(change) * 100)))
        path = os.path.join(out_dir, "%s_%s%s" % (base, letters[n - 1], extension_for(out_mime)))
        try:
            with open(path, "wb") as f:
                f.write(image)
        except OSError as e:
            problems.append("image %d: could not save it: %s" % (n, e))
            continue
        if note:
            notes.append(note)
        if more_images_note(result):
            problems.append(more_images_note(result))
        saved.append((path, letters[n - 1]))
        cutout = png_has_alpha(image) and not mask_bytes  # its own transparency is kept (no mask to show)
        # A new image is shown at its own size, so the node's Resize and Uncrop do nothing to it.
        own = list(returned) if new_image and returned else None
        takes.append({"clip": loader_clip_path(comp, path), "file": os.path.basename(path),
                      "frame": None if new_image else frame, "sent": own or [geo[2], geo[3]],
                      "plate": own or [geo[4], geo[5]], "offset": [geo[0], geo[1]],
                      "alpha_from_input": not new_image and not cutout, "cutout": cutout, "model": model})
        added.append(len(takes) - 1)

    if added:
        node.SetData(TAKES_KEY, json.dumps(takes))
        comp.StartUndo("Nano Banana node")
        try:
            show_take(comp, node, parts, takes, added[0])
        finally:
            comp.EndUndo(True)
        add_take_loaders(comp, node, saved, loader_tag, new_image, frame, geo, prompt)
    if not new_image or ref_images:
        clicked, late = dismiss_render_dialogs(fusion, comp, tries=3)
        dialog_problem = "" if clicked else (late if dialog_problem else "")
    if not added:
        if problems and all("cancel" in p for p in problems):
            return False, "Cancelled: nothing was changed."
        return False, "; ".join(problems) or "No image came back."
    message = "%s. %d new take%s in %s." % (take_status(takes, added[0]), len(added),
                                             "" if len(added) == 1 else "s", out_dir)
    pool, trouble = add_to_media_pool(fusion, [path for path, _ in saved])
    problems += [trouble] if trouble else []
    message += pool
    if len(takes) > 1:
        message += " Previous and Next switch takes."
    size_text = size_note if new_image else provider.size_note(values["size"], (geo[2], geo[3]))
    for extra in ([stretch] if stretch else []) + ([size_text] if size_text else []) + \
            (["Problems: " + "; ".join(problems)] if problems else []) + \
            (["Fusion's Render completed box could not be closed: " + dialog_problem] if dialog_problem else []) + \
            (["%s said: %s" % (provider.name, notes[0])] if notes else []):
        message += " " + extra
    return True, message
