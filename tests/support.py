"""Finds the code under test, wherever it lives: names are looked up over all its modules."""
import glob
import importlib
import importlib.util
import os
import pkgutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGES = os.path.join(ROOT, "Modules", "Python")
sys.dont_write_bytecode = True


def _load():
    if os.path.isdir(os.path.join(PACKAGES, "cvt_nano_banana")):
        sys.path.insert(0, PACKAGES)
        package = importlib.import_module("cvt_nano_banana")
        found = pkgutil.walk_packages(package.__path__, "cvt_nano_banana.")
        return [package] + [importlib.import_module(m.name) for m in found]
    path = glob.glob(os.path.join(ROOT, "Scripts", "Comp", "cvt_nano_banana_v*.py"))[0]
    spec = importlib.util.spec_from_file_location("cvt_nano_banana_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [module]


MODULES = _load()


class Code(object):
    def __getattr__(self, name):
        for module in MODULES:
            if hasattr(module, name):
                return getattr(module, name)
        raise AttributeError(name)


nb = Code()


def patch(test, name, value):
    """Replace `name` in every module that has it, until the test ends."""
    held = [m for m in MODULES if hasattr(m, name)]
    assert held, name
    for module in held:
        test.addCleanup(setattr, module, name, getattr(module, name))
        setattr(module, name, value)


def set_resolve(test, resolve):
    """Give the code the Resolve app that Fusion gives the script as a global."""
    for module in MODULES:
        if module.__name__.endswith(".session"):
            test.addCleanup(setattr, module, "resolve", None)
            module.resolve = resolve
            return
    module = MODULES[0]
    module.resolve = resolve
    test.addCleanup(lambda: module.__dict__.pop("resolve", None))
