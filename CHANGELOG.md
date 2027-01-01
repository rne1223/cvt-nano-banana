# Changelog

Newest first. The script, the Nano Banana node and the hotkey share one version number. Entries marked
**Node** are changes to the node itself. The Outpaint Canvas macro has its own numbers, at the end.

## Nano Banana

### 3.36

- Windows support: the request goes out with Python's urllib instead of curl, the key is kept in Windows
  Credential Manager, and drive-letter and network folders work. The Mac still uses curl and the Keychain.
- **Node:** Fixed on Windows: the node timed out waiting for Gemini, because its progress window left the
  request almost no time to run.
- **Node:** Images can be made by ComfyUI (FLUX.2 klein 4B) on your own computer: no key, no cost, nothing leaves the
  machine. It is the default model of new nodes; nodes already in a comp keep theirs and do not list it, so add
  a new node to use it. The script window has a box for ComfyUI's address.
- `python Modules/Python/cvt_nano_banana start-comfyui --folder PATH` starts ComfyUI at that address, in the
  terminal. The folder is remembered. It also works on the installed copy of the package.
- ComfyUI's memory is freed after each job, so Resolve has it. Untick "Free its memory after each job" in the
  script window to keep the models loaded; the next image then starts sooner.
- The script window's Cancel stops a running request, and it says so when the pictures are too big to send.
- A key with characters a Gemini key never has is no longer written to the fallback key file (both systems).
- The script is split into the `cvt_nano_banana` package (`Modules/Python`), started by a small launcher in
  `Scripts/Comp`. Both must be installed.
- `install.py` copies everything into the apps' folders, and moves files of other versions to
  `~/.cvt/older_versions`.
- The version history moved from the script and the macros to this file.

### 3.35

- Renumbered to match the node (its credit and Comments say MIT License).
- **Node:** The node's credit and Comments say MIT License (they still had the old own-use wording).

### 3.34

- In ACES projects the media pool tag is Inverse sRGB Piecewise (Inverse Display D65).

### 3.33

- In a color-managed project the pictures added to the media pool are tagged sRGB (ACES: IDT sRGB (Texture) -
  CSC; DaVinci color managed: Input Color Space sRGB).

### 3.32

- The prompt goes in each new Loader's Comments (Settings tab); a layer's Loader gets its Cutout description,
  the background's the Background text.

### 3.31

- Fixed: the node's progress window flashed and vanished and nothing was made (a window left from an earlier
  click stopped it). Every window now shares one event loop that carries on.

### 3.30

- Fixed: after you saved the key from the node, the progress window never opened and the Status stayed on
  Working. Saving the key now ends that click (Status: click Generate again); a key Gemini refuses is removed,
  so the next Generate asks for a new one.

### 3.29

- A Get a Key button in the Gemini key window opens Google AI Studio's API key page.

### 3.28

- The Gemini key window says the key is private: in your Keychain under your login, sent only to Google, never
  stored in the comp, the project or a file.

### 3.27

- The Gemini key window shows its whole first line (it was squashed) and opens more compact.

### 3.26

- Released under the MIT License. The node has no Gemini key field any more: its first Generate asks for the
  key in a window with a password box, so a key never goes into a comp, an autosave, a project backup or a
  copied node. A key left in an older node's field is moved into the Keychain and the field cleared and
  hidden.
- **Node:** No Gemini key field on the node any more: the first Generate asks for the key in a window with a
  password box, so a key never goes into the comp (autosaves, project backups, copied nodes). The API Key
  section keeps Forget Key. Released under the MIT License (see LICENSE).

### 3.25

- Safer key handling: a key with a space, quote or line break in it is refused before it is sent, and the
  settings file can only be changed by you.

### 3.24

- The nodes it adds go to the left of the selected node and lower, each take a row flowing right toward it
  (Loader, Resize, Uncrop, Merge): the first row 1.5 below the node, ending 2 left of it, more takes below. If
  that spot is taken they go further down. Layers are one row each, flowing into a column of Merges.

### 3.23

- The nodes it adds are named with Fusion's tool type first, then the take, as in LTX Inpaint Video:
  Loader_NB3_f1035_inpaint_B, Resize\_..., Crop_Uncrop\_..., MatteControl\_... and Dissolve_Solid\_... for
  layers. Merges keep Fusion's own names (Merge1 ...).

### 3.22

- Renumbered to match the macro (the node's prompt boxes are taller, so a long prompt can be read without
  scrolling).
- **Node:** Taller boxes, so a long prompt can be read without scrolling: Prompt and Background show 10 lines,
  each Cutout 3.

### 3.21

- Layers mode has a Background box. Empty, the background is filled in with what would be behind the items, as
  before; with text it is a new background that matches the items' light and camera, for example for a green
  screen shot. The Layer boxes are now Cutout 1, Cutout 2 ... (Cutout 1 is the one furthest back), so they are
  not mistaken for the background, and the files end in background, cutout1\_\<item> and so on instead of
  L1_background, L2\_\<item>. Nodes added with v3.20 keep working, without the Background box.
- **Node:** Mode Layers has a Background box: empty fills in what is behind the items, text makes a new
  background that matches them (for a green screen shot). The Layer boxes, Layer Masks and the Add and Remove
  buttons are now called Cutout, so Cutout 1 is not mistaken for the background.

### 3.20

- File names start with the project and the clip:
  \<project>\_\<clip>\_\<model>\_f\<frame>\_\<kind>\_\<letter>, for example NYC_sh010_nb3_f1045_inpaint_A.png
  (the project is cut at 30 characters, the clip at 40; a clip name that starts with the project keeps it
  once; Fusion Studio has no project name). In Resolve every new image also goes into the media pool, in a
  Nano Banana bin inside the VFX bin, to browse on the Edit page. Layers mode has a box for each layer instead
  of one prompt split by Returns (Add Layer and Remove Last Layer on the node); box 1 goes with Layer Mask 1,
  and so on. "Use plate pixels in layers" is now "Use original pixels in layers". New checkbox "Keep shadows
  in layers": each item brings a soft contact shadow, and the background stays clean. Fix: when the comp
  already had a Loader of the same name, the new image's Resize was connected to the old Loader. Fix: no more
  false note that the Render completed box could not be closed, which also kept the window open. Fix: after
  the window was used in Fusion Studio, the node in Resolve saved its images in Resolve's Templates folder
  instead of the project's VFX folder.
- **Node:** Mode is the first control. In Mode Layers the Prompt makes way for a box for each layer, with Add
  Layer and Remove Last Layer; box 1 goes with Layer Mask 1, and so on. Use plate pixels in layers is now Use
  original pixels in layers. New checkbox: Keep shadows in layers. The NBShow... inputs are hidden sections
  that open and close: Fusion keeps their state in the comp, so the right boxes are there when it is opened
  again.

### 3.19

- A new image comes in exactly as it was generated: only a Loader, no Resize or Uncrop, and the node shows it
  at its own size instead of stretched to the comp. Every model now sends PNGs, not JPEGs: full color detail
  and no compression, at the same price (the files are bigger). The hotkey file and the macro are renumbered
  to match.

### 3.18

- Layers are multiplied by their alpha once, not twice (the Loader did it on its Import tab and again on its
  Format tab), so soft edges are no longer dark and steam or hair no longer thin. The hotkey file and the
  macro are renumbered to match.

### 3.17

- One file less to install: the node no longer needs cvt_NanoBanana_placeholder.png beside it, and the file
  can be deleted (nodes already in your comps do not need it either). The hotkey file and the macro are
  renumbered to match.
- **Node:** Cvt_NanoBanana_placeholder.png is no longer needed: this is the only macro file to install.

### 3.16

- The script never freezes, holds or retimes anything: "Use plate pixels in layers" takes the picture
  connected to Image as it is (no Time Stretcher), so freeze the plate yourself before the node. Every image
  that comes back repeats on all of the comp's frames; the Loaders used to be empty before the render range's
  first frame. The hotkey file and the macro are renumbered to match.

### 3.15

- New Mode "Layers" (Nano Banana 3): one request gives back the background with the items removed and filled
  in, plus each item as its own PNG with transparency, all lined up with the frame. List the items in the
  prompt, one per line, back to front, or give a mask for each (the node has four Layer Mask inputs; in the
  window, select the mask nodes with the plate). Every layer comes in as a Loader and a Resize, stacked with
  Merges and connected to nothing. "Use plate pixels in layers" fills each layer with your own plate, frozen
  on that frame, instead of Gemini's 8-bit picture. An image with transparency from "Prompt only" keeps it
  (its Loader multiplies by the alpha). In the window, the crop around a mask made of pixels (a Magic Mask, or
  a picture's alpha) is now found in the right place, and Reference 2 and 3 no longer stop with "The Saver did
  not write a frame". The hotkey file and the macro are renumbered to match.
- **Node:** New Mode Layers: the background filled in plus each item as a layer with transparency. List the
  items in the prompt, one per line, or connect a mask for each to Layer Mask 1-4 (new inputs). New checkbox:
  Use plate pixels in layers.

### 3.14

- Fusion Studio no longer stops with "Could not turn 'ProjectMedia:/...' into a folder": Resolve and Fusion
  Studio share the settings file, and a folder only one of them knows (ProjectMedia: is Resolve's) is replaced
  by this app's own default (comp:/Nano Banana/ in Fusion Studio, ProjectMedia:/VFX/Nano Banana/ in Resolve).
  The hotkey file and the macro are renumbered.

### 3.13

- Object removal and Outpainting are one Mode, "Fill mask" (Mode is now Fill mask or Prompt only). The node
  tells an outpaint from a removal by itself: when the area under the mask is black (as the Outpaint Canvas
  leaves it) it asks Gemini to continue the scene and names the files \_outpaint\_, otherwise it asks for a
  removal (\_inpaint\_). Nodes saved with Object removal or Outpainting chosen use Fill mask. In the window,
  Fill mask with no mask node and no prompt (or with an Outpaint Canvas node selected) outpaints the black
  areas. The hotkey file and the macro are renumbered to match.
- **Node:** Mode is Fill mask or Prompt only: Object removal and Outpainting are one choice, and the script
  sees an outpaint by the black under the mask.

### 3.12

- Fusion's "Render completed!" box is closed right after each frame is rendered, instead of once all of them
  are done, so it no longer sits over the progress window. The hotkey file and the macro are renumbered to
  match.

### 3.11

- Size "Exact" works for big images: Nano Banana 3 makes an exact size only up to 2048 pixels a side (a 3840 x
  3870 outpaint was refused), so a bigger image is asked for at the same shape at most 2048 a side and resized
  back up, and the status says so (choose 4K or 8K for more detail). The hotkey file and the macro are
  renumbered to match.

### 3.10

- A Forget Key button in the node's API Key section removes the Gemini key from this Mac (the Keychain item
  and the old key file) when you are done with the computer. The section now stays at the bottom, closed, once
  a key is saved (only the field is hidden), so the button can be reached. The Keychain item is renamed "CVT
  Nano Banana (Gemini key)"; a key saved under the old name is moved over by itself. The hotkey file and the
  macro are renumbered.
- **Node:** A Forget Key button in the API Key section removes the key from this Mac.

### 3.09

- The node's API Key field is in a closed section at the bottom, so a newly added node no longer shows it; the
  section hides once the key is saved. The temporary nodes Generate uses to render the Image input, mask and
  references are placed out of view, so they no longer flash up beside your nodes. The hotkey file and the
  macro are renumbered to match.
- **Node:** The API Key field is in a closed section at the bottom, so a new node does not show it; the
  start-up note in the viewer is reworded (Edit image / New image / first time).

### 3.08

- The window uses the node's names: Prompt assist is now Mode (Object removal, Outpainting, Prompt only), and
  the first list (edit a frame or make a new image) is "Start from". The Size list no longer says what costs
  the most. The hotkey file and the macro are renumbered to match.

### 3.07

- The node is easier to read and set up: Wording is now Mode (Object removal, Outpainting, Prompt only), Size
  lists only the sizes (a size the model does not make is reported when you click Generate), the slider is
  "Context around mask", and the node has an API Key field: paste your Gemini key there once and Generate
  saves it in your Keychain, clears the field and hides it. With nothing connected and no take yet, the viewer
  shows how to start instead of a tiny black image. The hotkey file and the macro are renumbered to match.
- **Node:** Shorter labels: Mode (Object removal, Outpainting, Prompt only), Size (Default, Exact, 512 ...
  8K); the slider is "Context around mask"; an API Key field that hides itself once the key is saved; with
  nothing connected and no take, the viewer shows how to start.

### 3.06

- The node has a "Room around mask" slider (default 35%): how much of the picture around the mask is sent with
  it, as a share of the mask's size. Less if the result pulls in too much, more if it needs more to match. The
  hotkey file and the macro are renumbered to match.
- **Node:** "Room around mask" slider (default 35%): how much picture around the mask is sent.

### 3.05

- The node also adds each new take to the comp as its own Loader (with a Resize back to the size sent and, for
  a crop, an Uncrop to the full plate), beside the node and connected to nothing, like the script window does.
  The hotkey file and the macro are renumbered to match.

### 3.04

- Size "Exact" works for small images: Nano Banana 3 refuses an exact size below its minimum (a 410 x 511 crop
  came back "resolution is outside the supported size range"), so a smaller image is asked for at the same
  shape scaled up to at least 1024 pixels on its short side, and the Resize brings it back to the size sent.
  The hotkey file and the macro are renumbered to match.

### 3.03

- Generate on the node no longer cancels itself: closing Fusion's Render completed boxes could press Return,
  which clicked the progress window's Cancel. The script now only clicks a box's OK button, and Return no
  longer cancels. Before its first take the node passes its Image input straight through (it showed a small
  black placeholder); add the node again from Effects > Macros to get this. The hotkey file and the macro are
  renumbered to match.
- **Node:** Until the first take the node passes its Image input straight through (it showed a small black
  placeholder). Renumbered to match the script.

### 3.02

- New Nano Banana node (Fusion macro cvt_NanoBanana_v3.02.setting, in Effects > Macros). Put the mask in the
  alpha of the picture you connect to Image (straight, not premultiplied); connect up to three Reference
  images; type the prompt in the node and click Generate. The node shows the result uncropped to the full
  frame with your mask in its alpha, and does not merge it, so you can track and relight it first. Previous
  and Next step through every take the node has made. With nothing connected to Image it makes a new image
  from the prompt. Temporary nodes are now added with nothing selected, so Fusion never wires or merges them
  into the comp. The hotkey file is renumbered to match.
- **Node:** First version (it starts at the script's version).

### 3.01

- New file names: \<model>\_\<clip>\_f\<frame>\_\<kind>\_\<letter>, for example
  nb3_B002C008_f1045_inpaint_A.jpg (kind: edit, inpaint with a mask, outpaint; a new image is
  \<model>\_\<clip>\_new\_\<letter>). The model tag (nb3, nbpro, nb21, nb2, nb2lite) also starts the Loader
  names (NB3_f1045_inpaint_A). The clip is the timeline clip's name (so a renamed Fusion composition clip
  names the files), without its file extension. The Size list shows only the sizes the chosen model makes,
  with their pixel sizes: Nano Banana 3 adds 8K and "Exact", which returns the image at exactly the size sent
  (or the comp size for a new image), so nothing is stretched. The hotkey file is renumbered to match.

### 3.00

- Renamed Nano Banana (was Nano Banana Edit Frame), as it now makes new images as well as editing frames:
  cvt_nano_banana_v3.00.py with the hotkey file cvt_nano_banana_hotkey_v3.00.fu (still Shift+Alt+G). Your
  settings and Gemini key carry over. v2.24 was not released on its own; its masks and New image mode are part
  of this version.

### 2.24

- Masks. Select the plate node and a mask node (Polygon, B-Spline, Magic Mask ...): the script crops around
  the mask, sends the crop and the mask, and the model changes only the white area of the mask, so the prompt
  can stay empty for a removal. Each result gets a Resize, an Uncrop and a Merge over the plate through your
  mask, so nothing outside the mask changes. New Mode choice: "New image from the prompt" makes a brand new
  image from the prompt alone (in the comp's shape) and adds it as a Loader. The hotkey file is renumbered to
  match.

### 2.23

- The images go to ProjectMedia:/VFX/Nano Banana/ (in Fusion Studio comp:/Nano Banana/), named like the other
  VFX folders; the old nano_banana folder setting is switched to it, and images already saved there stay where
  they are. New model choice: Nano Banana 3. The hotkey file is renumbered to match.

### 2.22

- New tick "Close this window when done" (section 3, on by default): after a successful run the window closes
  by itself and shows the Fusion page again. It stays open when there is something to read (a problem, a
  stretched result, or the Render completed box could not be closed), or if the tick is off. The result is
  always printed to the Console.

### 2.21

- The Loaders (with their Resize and Uncrop) go to the nearest free spot beside the selected node: the first
  row below it, then further right along that row, before it goes down a row. Before, a busy comp could push
  them far below everything else.

### 2.20

- The Wording choice is called Prompt assist in the window, and the hint under section 1 is shorter: for an
  outpaint, choose "Fill the black area" and leave the prompt empty.

### 2.19

- Outpainting. The keep-everything-else tick is now a Wording choice: remove things (as before), fill the
  black area (for the new cvt_NanoBananaOutpaintCanvas macro; the prompt may be empty), or none. The frame is
  sent with its alpha flattened onto black (Gemini cannot use an alpha, so the black is what it fills). The
  nearest Gemini aspect ratio (when the frame is within 3% of one) is sent with the request, and the status
  line says if the result came back in a different shape and the Resize therefore stretches it.

### 2.18

- The Gemini key is kept in your macOS Keychain (encrypted, no password to type), not in a file. A key from
  the old ~/.cvt/gemini_api_key.txt is moved into the Keychain the first time the window opens and the file is
  deleted. If the Keychain cannot be used the key goes back to the 0600 file, and the window says so.

### 2.17

- The Resize and Uncrop are placed from where the Loader really ended up (Fusion put the Loader about one grid
  unit off the spot asked for, so the Resize landed on it).

### 2.16

- The Resize and Uncrop nodes sit 3 grid units apart (it was 2), so a Loader with its thumbnail no longer
  overlaps the Resize below it; positions are also set after the nodes are made, in case Fusion moved them.

### 2.15

- Window layout: the new tick no longer covers the bottom of the prompt box (a fixed gap above it), and the
  window is shorter, with no empty band above the status area.

### 2.14

- New tick under the prompt, "Add the keep-everything-else wording" (on by default): a fixed sentence block is
  added after your text, telling the model to fill what it removes with what would naturally be behind it,
  keep everything else identical and add nothing new. Untick it for edits that should change the whole look.

### 2.13

- The v2.12 button swap did not show (hiding buttons does not work in these windows), so the teal default
  button itself changes: it says Generate until a run succeeds, then it says Close and closes the window;
  Cancel is greyed out. Change the prompt or an option and it says Generate again.

### 2.12

- The DONE heading is bright orange (and a failure is red). When the job is done Generate and Cancel are
  hidden and a separate teal Close button, the window's default button, takes their place; Return now closes.
  Change the prompt or an option and Generate comes back.

### 2.11

- Fusion Studio fixes. The temporary Saver is added and given its file name with the comp locked, so Studio no
  longer opens its "Save File" browser for it. The "Render completed!" box is found in Studio too (its window
  is named with .comp on the end).

### 2.10

- When the job is done, Generate is drawn grey (it was still teal, as the window's default button) and Close
  is the teal one. Installed for Fusion Studio too (its own Fusion/Scripts/Comp and Fusion/Config folders).

### 2.09

- The API key box says "Key saved" when a key is already kept in ~/.cvt, and a key you type is saved when you
  click Generate (not only after a successful run). Updating the script never asks for the key again.

### 2.08

- The render range of the Fusion page is put back after the frame render (it was left on the single frame).
  When the job is done the Close button turns big and teal and Generate is greyed out until you change
  something, so Generate is not hit again by accident. The search for Fusion's "Render completed!" box is
  wider (it finds the app by name as well as by process id, and any window with an OK button and that text),
  and when it still cannot close the box the window lists the windows it saw.

### 2.07

- Each Loader gets two nodes after it (new "Add Resize and Uncrop nodes" tick in section 3): a Resize back to
  the size of the frame that was sent to Gemini, then, when the selected node was a Crop, a Crop with negative
  offsets and the size of the original plate that puts the pixels back where they were.

### 2.06

- The script clicks OK on Fusion's "Render completed!" box that the frame render leaves on screen, so only
  this window is left. This needs the app (DaVinci Resolve or Fusion Studio) to be allowed under System
  Settings > Privacy & Security > Accessibility; without it the box stays and the window says so. The hotkey
  file is renumbered to match.

### 2.05

- One script for the Fusion page in DaVinci Resolve and for Fusion Studio. In Fusion Studio the images go to
  comp:/nano_banana/ and are named after the composition (without its \_v### tag), as the pre-render scripts
  do; the comp must have been saved once. The frame sent is always the node's output at the current frame of
  the Fusion page (the timeline-frame fallback is gone). The Loaders now start to the right of the source
  node, clear of its wires. A big DONE / NOTHING ADDED status shows when the job ends, with Close. New hotkey
  file: Shift+Alt+G (now cvt_nano_banana_hotkey_v3.01.fu).

### 2.04

- The folder is now ProjectMedia:/VFX/nano_banana/ (lowercase with an underscore, like ltx_inpaint_stills)
  with no sub-folder for each shot. A folder saved by an earlier version is switched to it.

### 2.03

- File names are nb\_\<source>\_f\<frame>\_\<letter>.png (A, B, C ... carry on from the letters already in the
  folder, so nothing is overwritten and Fusion never reads the names as an image sequence). The Loaders are
  laid out left to right on a free row below the node and are not connected (no auto Merge), and no file
  dialog opens. The window shows a progress bar while Gemini works.

### 2.02

- Saves like Saver Bake: the folder is now ProjectMedia:/VFX/NanoBanana/\<Timeline>\_\<Source>\_\<Index>/
  (next to VFX/Savers), and the Loader gets a ProjectMedia:/... path so it follows the project. An old saved
  CVT_Nano_Banana folder is updated.

### 2.01

- New Variations choice (1, 2 or 3) in section 2: the same frame and prompt are sent that many times, each
  result is saved as \_v1, \_v2 ... and gets its own Loader.

### 2.00

- Now runs on the Fusion page. It edits the selected node's output at the current frame instead of the
  timeline frame, saves into a Resolve path name such as ProjectMedia:/VFX/nano_banana/, puts the frame number
  in the file name, and adds a Loader instead of importing into the media pool.

## Outpaint Canvas macro

### Outpaint Canvas 1.08

- The node's credit and Comments say MIT License too.

### Outpaint Canvas 1.07

- Released under the MIT License, with Nano Banana v3.26.

### Outpaint Canvas 1.06

- No control can be keyframed: Canvas Width and Height, Picture Size, Filter and Picture Position are the
  macro's own controls, not animatable.

### Outpaint Canvas 1.05

- Filter has no keyframe button (it is a plain list now).

### Outpaint Canvas 1.04

- A Set to Image Size button fills Canvas Width and Height with the image's size (the sliders could not set
  themselves); then drag one for more canvas.

### Outpaint Canvas 1.03

- No checkbox: Canvas Width and Height set themselves to the Image input's size the first time the node
  renders with an image, then work as before (drag one to add canvas). Set both to 0 to take a new image's
  size.

### Outpaint Canvas 1.02

- The canvas is the Image input's size to start with (Canvas = Image Size, on), so making the Picture Size
  smaller is all an outpaint needs. Untick it to type a canvas size.

### Outpaint Canvas 1.01

- The notes name the script by its new name, Nano Banana (was Nano Banana Edit Frame).

### Outpaint Canvas 1.00

- First version. The canvas starts at 1920 x 1080 (16:9).
