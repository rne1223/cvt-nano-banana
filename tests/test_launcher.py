"""The launcher in Scripts/Comp: it finds the package, checks its version and hands over Fusion's globals."""
import contextlib
import glob
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import PACKAGES, ROOT, nb, patch  # noqa: E402

LAUNCHER = glob.glob(os.path.join(ROOT, "Scripts", "Comp", "cvt_nano_banana_v*.py"))[0]


class Launcher(unittest.TestCase):
    def run_launcher(self, folders):
        app = type("App", (), {"MapPathSegments": lambda self, path: folders})()
        given = {"__name__": "__main__", "resolve": "R", "fusion": app, "comp": "C", "bmd": "B"}  # no __file__
        self.calls, printed, path = [], io.StringIO(), list(sys.path)
        self.addCleanup(sys.path.__setitem__, slice(None), path)
        patch(self, "main", lambda *args: self.calls.append(args))
        with open(LAUNCHER, encoding="utf-8") as f, contextlib.redirect_stdout(printed):
            exec(compile(f.read(), LAUNCHER, "exec"), given)
        self.app = app
        return printed.getvalue()

    def test_starts(self):
        for folders in ({1: "nowhere", 2: PACKAGES + os.sep}, [PACKAGES]):  # Fusion gives a table or a list
            self.assertEqual(self.run_launcher(folders), "")
            self.assertEqual(self.calls, [("R", self.app, "C", "B")])

    def test_not_installed(self):
        self.assertIn("Install it again", self.run_launcher({1: "nowhere"}))
        self.assertEqual(self.calls, [])

    def test_other_version(self):
        patch(self, "VERSION", "0.1")
        self.assertIn("Install both again", self.run_launcher([PACKAGES]))
        self.assertEqual(self.calls, [])

    def test_versions_match_the_file_name(self):
        self.assertIn("_v%s.py" % nb.VERSION, LAUNCHER)


if __name__ == "__main__":
    unittest.main()
