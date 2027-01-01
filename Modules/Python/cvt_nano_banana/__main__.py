"""Commands for a terminal. Run the package's folder, in the repository or where install.py put it:

    python Modules/Python/cvt_nano_banana start-comfyui --folder D:\\ComfyUI
"""
import os
import sys

if not __package__:  # run as a folder: Python then looks for modules in it, where our platform/ hides its own
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cvt_nano_banana", description="Nano Banana for DaVinci Resolve and Fusion")
    commands = parser.add_subparsers(dest="command", metavar="command", required=True)
    start = commands.add_parser(
        "start-comfyui", allow_abbrev=False, help="start ComfyUI where the node and the script window expect it",
        description="Start ComfyUI at the address in the script window. It runs in this terminal until you press "
                    "Ctrl+C. Options not listed here are passed on to ComfyUI, for example --lowvram.")
    start.add_argument("--folder", help="where ComfyUI is installed; remembered, so needed only once")
    options, extra = parser.parse_known_args(argv)
    from cvt_nano_banana.providers.comfyui.start import start_comfyui
    return start_comfyui(options.folder, extra)


if __name__ == "__main__":
    sys.exit(main())
