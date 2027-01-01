"""install.py, into a temporary folder."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import install  # noqa: E402

OLD = [os.path.join("Scripts", "Comp", "cvt_nano_banana_v3.35.py"), os.path.join("Macros", "cvt_NanoBanana_v3.09.setting"),
       os.path.join("Macros", "cvt_NanoBananaOutpaintCanvas_v1.07.setting"),
       os.path.join("Config", "cvt_nano_banana_hotkey_v3.35.fu")]
OTHERS = [os.path.join("Macros", "Glow_v1.00.setting"), os.path.join("Macros", "My cvt_NanoBanana_v3.35.setting"),
          os.path.join("Scripts", "Comp", "cvt_nano_banana_v3.35.py.bak")]


class Install(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.app, self.older = os.path.join(self.folder, "Fusion"), os.path.join(self.folder, "older")
        patcher = mock.patch.object(install, "OLDER", self.older)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in OLD + OTHERS + [os.path.join(install.PACKAGE, "gone.py")]:
            path = os.path.join(self.app, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(name)

    def files(self, folder):
        return sorted(os.path.relpath(os.path.join(d, n), folder) for d, _, names in os.walk(folder) for n in names)

    def run_it(self, **options):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            install.install(self.app, **options)
        return out.getvalue()

    def test_dry_run(self):
        before = self.files(self.folder)
        self.assertEqual(self.run_it(dry_run=True).count("would move to"), len(OLD))
        self.assertEqual(self.files(self.folder), before)

    def test_older_versions_are_moved(self):
        for _ in range(2):  # again with a copy already there
            self.run_it()
            self.assertEqual(self.files(self.older), sorted(OLD))
            shutil.copy(os.path.join(self.older, OLD[0]), os.path.join(self.app, OLD[0]))
        now = self.files(self.app)
        for name in OTHERS:
            self.assertIn(name, now)
        self.assertNotIn(os.path.join(install.PACKAGE, "gone.py"), now)
        self.assertEqual(len([n for n in now if "cvt_nano_banana_v" in n and n.endswith(".py")]), 2)


if __name__ == "__main__":
    unittest.main()
