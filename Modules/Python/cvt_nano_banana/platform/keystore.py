"""The API key's place: the macOS Keychain or Windows Credential Manager, or, only if that cannot be used, a
file only the user can read."""

import ctypes
import os
import re
import subprocess

from ..common import CVT_DIR, IS_WINDOWS, KEY_STORE, SCRIPT_TITLE

KEY_PATH = os.path.join(CVT_DIR, "gemini_api_key.txt")  # the old place; a fallback only
KEYCHAIN_SERVICE = "CVT Nano Banana (Gemini key)"
OLD_KEYCHAIN_SERVICE = "CVT Nano Banana Edit Frame (Gemini key)"  # before v3.10; moved over when found
KEYCHAIN_ACCOUNT = "gemini_api_key"
# The characters a Gemini key can have. Anything else (a space, a quote, a line break) is refused before the
# key is stored or sent, so it can never add an option to curl's settings (v3.25).
KEY_PATTERN = re.compile(r"^[A-Za-z0-9._~+/=-]+$")
SECURITY = "/usr/bin/security"


class _Credential(ctypes.Structure):
    """Windows' CREDENTIALW."""
    _fields_ = [("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p),
                ("Comment", ctypes.c_wchar_p), ("LastWritten", ctypes.c_uint32 * 2),
                ("CredentialBlobSize", ctypes.c_uint32), ("CredentialBlob", ctypes.c_void_p),
                ("Persist", ctypes.c_uint32), ("AttributeCount", ctypes.c_uint32),
                ("Attributes", ctypes.c_void_p), ("TargetAlias", ctypes.c_wchar_p),
                ("UserName", ctypes.c_wchar_p)]


CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2  # kept for this Windows user on this PC, not roamed to others


def _credential_api():
    """advapi32 with the Credential Manager calls declared (64-bit pointers need it)."""
    api = ctypes.WinDLL("advapi32")
    api.CredReadW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                              ctypes.POINTER(ctypes.POINTER(_Credential))]
    api.CredWriteW.argtypes = [ctypes.POINTER(_Credential), ctypes.c_uint32]
    api.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    for call in (api.CredReadW, api.CredWriteW, api.CredDeleteW):
        call.restype = ctypes.c_int
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    return api


def _credential_find(service):
    api = _credential_api()
    found = ctypes.POINTER(_Credential)()
    if not api.CredReadW(service, CRED_TYPE_GENERIC, 0, ctypes.byref(found)):
        return ""
    try:
        cred = found.contents
        if not cred.CredentialBlob:
            return ""
        return ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize).decode("utf-8", "replace").strip()
    finally:
        api.CredFree(found)


def _credential_write(service, key):
    data = key.encode("utf-8")
    blob = ctypes.create_string_buffer(data, len(data))
    cred = _Credential(Type=CRED_TYPE_GENERIC, TargetName=service, UserName=KEYCHAIN_ACCOUNT,
                       CredentialBlobSize=len(data), CredentialBlob=ctypes.cast(blob, ctypes.c_void_p),
                       Persist=CRED_PERSIST_LOCAL_MACHINE)
    return bool(_credential_api().CredWriteW(ctypes.byref(cred), 0))


# The keychain_ functions use the macOS Keychain, or Credential Manager on Windows.
def _keychain_find(service):
    if IS_WINDOWS:
        return _credential_find(service)
    try:
        proc = subprocess.run([SECURITY, "find-generic-password", "-a", KEYCHAIN_ACCOUNT,
                               "-s", service, "-w"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.decode("utf-8", "replace").strip() if proc.returncode == 0 else ""


def keychain_delete(service=None):
    """Delete the key's Keychain item (KEYCHAIN_SERVICE by default). True if one was deleted."""
    if IS_WINDOWS:
        return bool(_credential_api().CredDeleteW(service or KEYCHAIN_SERVICE, CRED_TYPE_GENERIC, 0))
    try:
        proc = subprocess.run([SECURITY, "delete-generic-password", "-a", KEYCHAIN_ACCOUNT,
                               "-s", service or KEYCHAIN_SERVICE],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def keychain_read():
    """The key stored in the login Keychain, or "". A key under the name used before v3.10 is
    moved to the new name."""
    key = _keychain_find(KEYCHAIN_SERVICE)
    if key:
        return key
    old = _keychain_find(OLD_KEYCHAIN_SERVICE)
    if old and keychain_write(old):
        keychain_delete(OLD_KEYCHAIN_SERVICE)
    return old


def forget_key():
    """Remove the Gemini key from this computer: both Keychain names and the old key file. Returns the
    list of what was removed."""
    removed = []
    for service in (KEYCHAIN_SERVICE, OLD_KEYCHAIN_SERVICE):
        while keychain_delete(service):  # in case it is in more than one keychain
            removed.append("the %s item \"%s\"" % (KEY_STORE, service))
    if os.path.exists(KEY_PATH):
        try:
            os.remove(KEY_PATH)
            removed.append(KEY_PATH)
        except OSError:
            pass
    return removed


def keychain_write(key):
    """Store the key in the login Keychain. True only if it reads back the same.

    The key goes in on stdin to `security -i`, never on a command line, so it does not show in
    the process list."""
    key = (key or "").strip()
    if not key or not KEY_PATTERN.match(key):
        return False
    if IS_WINDOWS:
        return _credential_write(KEYCHAIN_SERVICE, key) and keychain_read() == key
    command = 'add-generic-password -a "%s" -s "%s" -w "%s" -U\n' % (
        KEYCHAIN_ACCOUNT, KEYCHAIN_SERVICE, key)
    try:
        proc = subprocess.run([SECURITY, "-i"], input=command.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and keychain_read() == key


def load_api_key(typed=""):
    """The key typed in the window, else GEMINI_API_KEY, else the Keychain, else the old key file
    (which is moved into the Keychain and deleted)."""
    typed = (typed or "").strip()
    if typed:
        return typed
    env = os.environ.get("GEMINI_API_KEY", "").strip()
    if env:
        return env
    stored = keychain_read()
    if stored:
        return stored
    try:
        with open(KEY_PATH) as f:
            old = f.read().strip()
    except OSError:
        return ""
    if not KEY_PATTERN.match(old):  # not a key (older versions could save one like this): ask again
        return ""
    if keychain_write(old):  # moved: the file is not needed any more
        try:
            os.remove(KEY_PATH)
            print("%s: moved the Gemini key from %s into your %s and deleted the file."
                  % (SCRIPT_TITLE, KEY_PATH, KEY_STORE))
        except OSError:
            pass
    return old


def save_api_key(key):
    """Keep the key in the Keychain. Returns "keychain", or "file" if the Keychain could not be used
    and the key went into a file only the user can read, or "" when it was not saved."""
    key = (key or "").strip()
    if not KEY_PATTERN.match(key):  # never a Gemini key: keep it out of the file too
        return ""
    if keychain_write(key):
        try:
            os.remove(KEY_PATH)  # an older copy in the file is no longer wanted
        except OSError:
            pass
        return "keychain"
    try:
        os.makedirs(CVT_DIR, exist_ok=True)
        fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key)
        print("%s: the %s could not be used, so the key was saved in %s." % (SCRIPT_TITLE, KEY_STORE, KEY_PATH))
        return "file"
    except OSError as e:
        print("%s: could not save the API key: %s" % (SCRIPT_TITLE, e))
        return ""
