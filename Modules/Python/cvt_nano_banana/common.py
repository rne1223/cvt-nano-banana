"""What every part shares: the product's name and version, and the system it runs on."""

import os
import sys

IS_WINDOWS = sys.platform == "win32"
KEY_STORE = "Windows Credential Manager" if IS_WINDOWS else "Keychain"  # named in messages
COMPUTER = "PC" if IS_WINDOWS else "Mac"

SCRIPT_TITLE = "Nano Banana"  # prefix for printed messages and window titles
VERSION = "3.35"                         # keep in sync with the launcher in Scripts/Comp
BRAND = "Creative Video Tips"            # shown at the end of every window title

# The settings file is here, and the API key's fallback file.
CVT_DIR = os.path.join(os.path.expanduser("~"), ".cvt")
