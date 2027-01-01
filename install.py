#!/usr/bin/env python3
"""Copy Nano Banana from this folder into DaVinci Resolve's and Fusion Studio's own folders.

    python install.py             install for each app found
    python install.py --dry-run   only show what would be copied

Files of other versions are moved to ~/.cvt/older_versions, so the apps do not show two of everything.
Quit the apps first when the node or the hotkey changed: they read those when they start."""
import glob
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join("Modules", "Python", "cvt_nano_banana")
FILES = (os.path.join("Scripts", "Comp", "cvt_nano_banana_v*.py"), os.path.join("Macros", "*.setting"),
         os.path.join("Config", "cvt_nano_banana_hotkey_v*.fu"))
OLDER = os.path.join(os.path.expanduser("~"), ".cvt", "older_versions")


def other_versions(target):
    """The files next to `target` that have its name with another version number."""
    version = re.compile(r"_v\d+\.\d+(?=\.\w+$)")
    folder, name = os.path.split(target)
    if not version.search(name) or not os.path.isdir(folder):
        return []
    return [os.path.join(folder, other) for other in sorted(os.listdir(folder))
            if other != name and version.search(other) and version.sub("", other) == version.sub("", name)]


def app_folders():
    """[(app, its Fusion folder)] for the apps that have been run on this computer."""
    if sys.platform == "win32":
        base = os.path.join(os.environ["APPDATA"], "Blackmagic Design")
        resolve = os.path.join(base, "DaVinci Resolve", "Support", "Fusion")
    else:
        base = os.path.expanduser("~/Library/Application Support/Blackmagic Design")
        resolve = os.path.join(base, "DaVinci Resolve", "Fusion")
    found = [("DaVinci Resolve", resolve), ("Fusion Studio", os.path.join(base, "Fusion"))]
    return [(app, folder) for app, folder in found if os.path.isdir(folder)]


def install(folder, dry_run=False):
    for pattern in FILES:
        for source in sorted(glob.glob(os.path.join(HERE, pattern))):
            target = os.path.join(folder, os.path.relpath(source, HERE))
            print("  " + target)
            if not dry_run:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(source, target)
            for old in other_versions(target):
                aside = os.path.join(OLDER, os.path.relpath(old, folder))
                print("  %s\n    moved to %s" % (old, aside) if not dry_run else "  %s\n    would move to %s" % (old, aside))
                if not dry_run:
                    os.makedirs(os.path.dirname(aside), exist_ok=True)
                    if os.path.exists(aside):
                        os.remove(aside)
                    shutil.move(old, aside)
    target = os.path.join(folder, PACKAGE)
    print("  " + target + os.sep)
    if not dry_run:
        if os.path.isdir(target):  # so a module that was removed or renamed does not stay behind
            shutil.rmtree(target)
        shutil.copytree(os.path.join(HERE, PACKAGE), target, ignore=shutil.ignore_patterns("__pycache__"))


def main():
    dry_run = "--dry-run" in sys.argv[1:]
    folders = app_folders()
    if not folders:
        print("Neither DaVinci Resolve nor Fusion Studio was found. Open the app once, then try again.")
        return 1
    for app, folder in folders:
        print("%s%s:" % ("Would install for " if dry_run else "Installed for ", app))
        install(folder, dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
