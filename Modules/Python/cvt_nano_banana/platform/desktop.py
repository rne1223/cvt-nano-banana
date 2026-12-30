"""The screen, and Fusion's own message boxes."""

import ctypes
import os
import re
import subprocess
import time

from ..common import IS_WINDOWS


def screen_area():
    """(left, top, width, height) of the screen, minus the menu bar (Windows: the main screen, minus
    the taskbar), in points, or None."""
    if IS_WINDOWS:
        try:
            user32 = ctypes.WinDLL("user32")
            area = (ctypes.c_long * 4)()  # left, top, right, bottom
            if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):  # SPI_GETWORKAREA
                return None
            scale = (user32.GetDpiForSystem() or 96) / 96.0  # to the units windows are placed in
        except (OSError, AttributeError):
            return None
        left, top, right, bottom = (int(v / scale) for v in area)
        return left, top, right - left, bottom - top
    script = ("ObjC.import('AppKit'); var p = $.NSScreen.screens.objectAtIndex(0).frame; "
              "var v = $.NSScreen.mainScreen.visibleFrame; "
              "[p.size.height, v.origin.x, v.origin.y, v.size.width, v.size.height].join(',')")
    try:
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", script],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
        primary_h, vx, vy, vw, vh = (float(v) for v in proc.stdout.decode().strip().split(","))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return int(vx), int(primary_h - vy - vh), int(vw), int(vh)


def centered_geometry(width, height):
    """UI Manager Geometry [x, y, w, h] that centres a window on the screen."""
    area = screen_area()
    if not area:
        return [300, 200, width, height]
    left, top, screen_w, screen_h = area
    width, height = min(width, screen_w - 40), min(height, screen_h - 40)
    return [left + (screen_w - width) // 2, top + (screen_h - height) // 2, width, height]


def dismiss_render_dialog(fusion, comp, tries=12):
    """Click OK on Fusion's "Render completed!" box (a window named after the comp) so it does not
    stay on screen. Returns (clicked, problem): problem is "" or why it could not be done.

    Uses System Events, which needs the app to be allowed under Privacy & Security > Accessibility.
    Mac only: on Windows a box, if Fusion shows one, is left for the user to close."""
    if IS_WINDOWS:
        return False, ""
    try:
        name = re.sub(r"\.comp$", "", comp.GetAttrs()["COMPS_Name"] or "")
    except Exception:
        name = ""
    script = (
        'set wanted to "%s"\n'
        'set wantedComp to wanted & ".comp"\n'
        'set seen to ""\n'
        'tell application "System Events"\n'
        '  set procs to every process whose unix id is %d or name is "Resolve" or name is "DaVinci Resolve" '
        'or name is "Fusion Studio" or name is "Fusion"\n'
        '  repeat with theProc in procs\n'
        '    repeat with w in windows of theProc\n'
        '      set wn to name of w\n'
        '      set isBox to (wn is wanted or wn is wantedComp)\n'
        '      if not isBox then\n'
        '        try\n'
        '          repeat with t in (static texts of w)\n'
        '            if (value of t as text) contains "Render completed" then set isBox to true\n'
        '          end repeat\n'
        '        end try\n'
        '      end if\n'
        '      set hasOK to false\n'
        '      try\n'
        '        set hasOK to exists button "OK" of w\n'
        '      end try\n'
        '      if isBox and hasOK then\n'
        '        click button "OK" of w\n'
        '        return "CLICKED"\n'
        '      end if\n'
        '      set tag to ""\n'
        '      if hasOK then set tag to " [OK]"\n'
        '      set seen to seen & wn & tag & " | "\n'
        '    end repeat\n'
        '  end repeat\n'
        'end tell\n'
        'return "NONE:" & seen') % (name.replace("\\", "\\\\").replace('"', '\\"'), os.getpid())
    seen = ""
    for _ in range(tries):
        try:
            proc = subprocess.run(["osascript", "-e", script], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=8)
        except (OSError, subprocess.SubprocessError):
            return False, "osascript did not run"
        out = proc.stdout.decode("utf-8", "replace").strip()
        err = proc.stderr.decode("utf-8", "replace")
        if proc.returncode != 0:
            if "not allowed" in err or "assistive" in err or "1002" in err or "-25211" in err:
                return False, "allow this app under System Settings > Privacy & Security > Accessibility"
            return False, "could not reach the app's windows (%s)" % err.strip()[:120]
        if out in ("CLICKED", "RETURNED"):
            return True, ""
        seen = out[5:] if out.startswith("NONE:") else out
        try:
            fusion.Wait(0.2)
        except Exception:
            time.sleep(0.2)
    # No such box: it was closed right after the render, which is no problem. Only an OK box that could
    # not be recognized is worth telling.
    return False, "windows seen: %s" % seen.strip(" |") if " [OK]" in seen else ""


def dismiss_render_dialogs(fusion, comp, tries=12):
    """Close every "Render completed!" box: each render can leave one. Returns (closed any, problem)."""
    clicked, problem = dismiss_render_dialog(fusion, comp, tries)
    closed = clicked
    for _ in range(8):
        if not clicked:
            break
        clicked, _ = dismiss_render_dialog(fusion, comp, tries=3)
    return closed, ("" if closed else problem)
