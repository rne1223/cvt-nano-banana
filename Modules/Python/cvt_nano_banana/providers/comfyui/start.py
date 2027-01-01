"""Start ComfyUI from a terminal, at the address the node and the script window use (see __main__.py)."""

import os
import subprocess
import time
import urllib.parse

from ...settings import load_settings, save_settings
from .client import Client, ComfyError, Unreachable

LOCAL = {"localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "::1": "::1"}


def say(text):
    print("Nano Banana: " + text, flush=True)


def find_comfyui(folder):
    """(its Python, its main.py) for the folder ComfyUI is in, or one just above or inside it; else None."""
    folder = os.path.abspath(os.path.expanduser(folder))
    portable = "ComfyUI_windows_portable"
    for root in (folder, os.path.join(folder, "ComfyUI"), os.path.join(folder, portable, "ComfyUI")):
        main = os.path.join(root, "main.py")
        if not os.path.isfile(main) or not os.path.isdir(os.path.join(root, "comfy")):
            continue
        for python in (os.path.join(os.path.dirname(root), "python_embeded", "python.exe"),  # their spelling
                       os.path.join(root, ".venv", "Scripts", "python.exe"),
                       os.path.join(root, "venv", "Scripts", "python.exe"),
                       os.path.join(root, ".venv", "bin", "python"), os.path.join(root, "venv", "bin", "python")):
            if os.path.isfile(python):
                return python, main
    return None


def command_line(python, main, host, port, extra=()):
    command = [python, "-s", main, "--listen", host, "--port", str(port)]
    if "python_embeded" in python:
        command.append("--windows-standalone-build")  # as its own run_nvidia_gpu.bat does
    if "--auto-launch" not in extra:
        command.append("--disable-auto-launch")  # no browser: the images are asked for in Resolve
    return command + list(extra)


def start_comfyui(folder=None, extra=()):
    """Run ComfyUI until it ends or Ctrl+C. Returns the exit code for the terminal."""
    settings = load_settings()
    client = Client(settings["comfyui_address"])
    try:
        parts = urllib.parse.urlsplit(client.address)
        host, port = LOCAL.get(parts.hostname), parts.port or 80
    except ValueError:
        say("%s is not an address. Correct it in the script window." % client.address)
        return 1
    if not host or parts.scheme != "http":
        say("the script window's ComfyUI address is %s, which is not this computer. Start it there, or change the "
            "address." % client.address)
        return 1

    found = find_comfyui(folder or settings["comfyui_folder"]) if folder or settings["comfyui_folder"] else None
    if folder and found:
        settings["comfyui_folder"] = os.path.abspath(os.path.expanduser(folder))
        save_settings(settings)
    try:
        client.check()
        say("ComfyUI is already running at %s." % client.address)
        return 0
    except Unreachable as e:
        if e.slow:
            say("something at %s is too busy to answer; it is probably ComfyUI, so nothing was started."
                % client.address)
            return 1
    except ComfyError:
        say("another program is using %s. Stop it, or change ComfyUI's address in the script window."
            % client.address)
        return 1
    if not found:
        where = folder or settings["comfyui_folder"]
        say("ComfyUI and its Python were not found in %s." % where if where else "where is ComfyUI?")
        say("give the folder it is installed in: start-comfyui --folder PATH")
        return 1

    python, main = found
    say("starting ComfyUI from %s. Press Ctrl+C to stop it." % os.path.dirname(main))
    process = subprocess.Popen(command_line(python, main, host, port, extra), cwd=os.path.dirname(os.path.dirname(main)))
    ready = False
    try:
        while process.poll() is None:
            if not ready and not client.problem():
                ready = True
                say("ComfyUI is ready at %s. Leave this terminal open while you work." % client.address)
            time.sleep(0.5)
    except KeyboardInterrupt:  # ComfyUI gets the Ctrl+C too
        say("stopping ComfyUI ...")
        try:
            process.wait(15)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            process.kill()
            process.wait()
        say("ComfyUI has stopped.")
        return 0
    say("ComfyUI ended by itself (exit code %s)%s" % (
        process.returncode, "." if ready else " before it was ready: its own messages above say why."))
    return process.returncode or (0 if ready else 1)
