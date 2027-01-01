# Nano Banana for Fusion

Edit a frame, remove or replace things, extend a picture, split a shot into layers or make a new image, without leaving
the Fusion page of DaVinci Resolve or Fusion Studio. The images are made by ComfyUI on your own computer, or by Google's
Nano Banana (Gemini image) models. On a Mac, or on Windows (new).

From [Creative Video Tips](https://creativevideotips.com), created by Chadwick.

**[Download NanoBanana-3.35.pkg](https://github.com/creativevideotips/cvt-nano-banana/releases/latest)** ·
**[Read the guide (PDF)](Nano_Banana_Guide.pdf)**

The download and the guide are for 3.35 on a Mac, which has only the Gemini models. For 3.36, with ComfyUI and Windows,
install from this repository (see Install).

## What it does

- **The Nano Banana node.** Add it in any comp, connect your plate with a mask in its alpha, type what should change
  and click **Generate**. Every result comes back as a take on the node (Previous / Next step through them) and as its
  own Loader, Resize and Uncrop on a row left of the node, so nothing in your comp is rewired.
- **Fill a mask.** Remove a sign, a person or a logo: only the masked area changes, everything else stays as it was.
- **Outpainting.** The Outpaint Canvas macro puts your picture on a bigger canvas, and the model fills the new area.
- **Layers.** One request splits a frame into a filled-in background and a separate layer, with transparency, for each
  item you describe or mask. It can also make a new background for a green screen shot. (Nano Banana 3 only.)
- **New images.** With nothing connected, it makes a new image from your prompt.
- **Your prompt is kept.** Each Loader it adds has the prompt in its Comments (Settings tab).
- **In Resolve** every image also goes into the media pool (VFX > Nano Banana). In a color-managed project it is
  tagged as sRGB.
- A script window (Workspace > Scripts, or Shift+Alt+G in the Nodes panel) does the same for the selected node.

## What you need

- A Mac with DaVinci Resolve or Fusion Studio (tested with DaVinci Resolve Studio and Fusion Studio), or a Windows PC
  with either (tested with DaVinci Resolve, not yet with Fusion Studio). ComfyUI has been tested on Windows only.
- **Python 3** from [python.org](https://www.python.org/downloads/), which Resolve and Fusion use for scripts.
- One of these to make the images; you choose under **Model**:
  - **ComfyUI** with the FLUX.2 klein 4B model, on your own computer: no key and no cost. See [ComfyUI](#comfyui).
  - A **Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey). Every image is billed by Google to
    your own account; nothing is sent until you click Generate.

## Install

Version 3.35 on a Mac (for 3.36 or Windows, see below):

1. Quit DaVinci Resolve and Fusion Studio.
2. Download **NanoBanana-3.35.pkg** from the [latest release](https://github.com/creativevideotips/cvt-nano-banana/releases/latest)
   and double-click it. It is signed and notarized by Apple, needs no password, installs for both apps and removes older
   versions of Nano Banana.
3. Open Resolve or Fusion Studio. In a comp press Shift+Space, type *NanoBanana* and add the node.
4. Click **Generate**. The first time, a small window asks for your Gemini key.

On Windows, or to install from this repository: quit the apps, then run `python install.py` in its folder. It copies
everything for each app it finds, and moves files of other versions to `.cvt/older_versions` in your home folder
(`--dry-run` only lists the files).

To install by hand instead, copy the files in this repository into your Fusion folders (`~/Library/Application
Support/Blackmagic Design/DaVinci Resolve/Fusion` for Resolve, `~/Library/Application Support/Blackmagic Design/Fusion`
for Fusion Studio; on Windows `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion` for Resolve,
`%APPDATA%\Blackmagic Design\Fusion` for Fusion Studio):

| File | Folder |
| --- | --- |
| `Scripts/Comp/cvt_nano_banana_v*.py` | `Scripts/Comp` |
| `Modules/Python/cvt_nano_banana` (the whole folder) | `Modules/Python` |
| `Macros/*.setting` | `Macros` |
| `Config/cvt_nano_banana_hotkey_v*.fu` (optional, the Shift+Alt+G hotkey) | `Config` |

The script, its `cvt_nano_banana` folder, the node and the hotkey must be the same version: take files of
older versions out of those folders. Restart the app afterwards.

## ComfyUI

1. Install [ComfyUI](https://github.com/Comfy-Org/ComfyUI). On Windows the portable version is enough. It was tested with
   version 0.50.0, on a graphics card with 8 GB and a computer with 32 GB of memory.
2. Put these three files (about 12 GB) in ComfyUI's `models` folder:

   | File | Folder in `models` |
   | --- | --- |
   | [flux-2-klein-4b-fp8.safetensors](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8/resolve/main/flux-2-klein-4b-fp8.safetensors) | `diffusion_models` |
   | [qwen_3_4b.safetensors](https://huggingface.co/Comfy-Org/flux2-klein-4B/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors) | `text_encoders` |
   | [flux2-vae.safetensors](https://huggingface.co/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors) | `vae` |

3. Start it, and leave it running while you work. You can start it yourself, or from this folder with

   ```
   python Modules/Python/cvt_nano_banana start-comfyui --folder PATH_TO_COMFYUI
   ```

   The folder is remembered, so the next time `start-comfyui` is enough. Ctrl+C stops it. Other options are passed on to
   ComfyUI.
4. Add a **new** Nano Banana node: **Model** is already ComfyUI. A node that was in the comp before keeps its Gemini model.

- Images are made at about 1 megapixel and resized to what was sent, so a smaller mask keeps more detail.
- After each job ComfyUI is told to let go of its memory, so Resolve has it. Loading the models again takes a few seconds.
  To keep them loaded, untick **Free its memory after each job** in the script window.
- ComfyUI on another computer works too: type its address in the script window. ComfyUI has no login, so do this only on a
  network you trust.
- To change the model or the steps, copy a file from `Modules/Python/cvt_nano_banana/providers/comfyui/workflows` to
  `.cvt/comfyui` in your home folder and change it there, or export your own from ComfyUI with Export (API). The names the
  nodes need are at the top of `providers/comfyui/__init__.py`.

## Your pictures and your API key stay private

With ComfyUI, pictures and prompts go only to the ComfyUI address in the script window, and there is no key. For Gemini:

- The key is saved in your **macOS Keychain** or **Windows Credential Manager**, locked to your login. Other users can't read it, and it is never
  written into the script, the settings file, a comp, an autosave or a project. (Only if that can't be used does
  it go in a file only you can read, and the window says so.)
- It is sent **only to Google**, over HTTPS (`generativelanguage.googleapis.com`), as a request header, never in a web
  address. On a Mac it is handed to Apple's `curl` privately, so it never shows in the list of running programs; on
  Windows the script sends it itself.
- Nothing is sent to Creative Video Tips or anyone else.
- **Forget Key** on the node removes it from your computer. If a computer is handed on, also delete the key at Google AI Studio.

## Good to know

- Results are made by an AI model: check them, and try more variations or a better prompt when one is off.
- The model picks the pixel size of what it returns; the Resize after each Loader puts it back to the size that was sent.
- The guide (for 3.35) covers the settings, prompting tips, layers, outpainting, file names and how to remove the key.
- What changed in each version is in the [changelog](CHANGELOG.md).

## License

[MIT](LICENSE). Copyright (c) 2026 Creative Video Tips.

Nano Banana and Gemini are Google products, and DaVinci Resolve and Fusion are Blackmagic Design products. This is an
independent tool, not made or endorsed by Google, Blackmagic Design, Black Forest Labs or ComfyUI.
