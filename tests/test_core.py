import os
import sys
import tempfile
import time
import unittest
import xml.dom.minidom as md

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rokkie.core import cleaner, scheduler, startup, tweaks  # noqa: E402
from rokkie.core.config import Config  # noqa: E402
from rokkie.core.utils import decode, human_size  # noqa: E402


class CleanerTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "a", "b"))
        with open(os.path.join(self.d, "a", "b", "x.bin"), "wb") as f:
            f.write(b"x" * 1000)
        with open(os.path.join(self.d, "old.tmp"), "wb") as f:
            f.write(b"y" * 500)
        old = time.time() - 5 * 86400
        os.utime(os.path.join(self.d, "old.tmp"), (old, old))

    def test_scan_matches_clean(self):
        size, files = cleaner.scan_dir(self.d, None)
        res = cleaner.CleanResult()
        cleaner.clean_dir(self.d, None, res)
        self.assertEqual((size, files), (res.freed, res.files))
        self.assertEqual(os.listdir(self.d), [])

    def test_age_filter_keeps_new_files(self):
        cutoff = time.time() - 2 * 86400
        res = cleaner.CleanResult()
        cleaner.clean_dir(self.d, cutoff, res)
        self.assertEqual(res.files, 1)
        self.assertTrue(os.path.exists(os.path.join(self.d, "a", "b", "x.bin")))

    def test_readonly_file_removed(self):
        p = os.path.join(self.d, "ro.txt")
        open(p, "w").write("1")
        os.chmod(p, 0o444)
        res = cleaner.CleanResult()
        cleaner.clean_dir(self.d, None, res)
        self.assertFalse(os.path.exists(p))

    def test_safety_guard(self):
        self.assertFalse(cleaner._safe("C:\\"))
        self.assertFalse(cleaner._safe("C:\\Windows"))
        self.assertTrue(cleaner._safe("C:\\Windows\\Temp"))

    def test_categories_unique(self):
        ids = [c.id for c in cleaner.CATEGORIES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(cleaner.default_ids()) <= set(ids))
        for c in cleaner.CATEGORIES:
            self.assertTrue(c.paths or c.special, c.id)


class SchedulerTests(unittest.TestCase):
    def test_xml_valid_for_all_frequencies(self):
        for freq in ("daily", "weekly", "monthly", "logon"):
            conf = {"frequency": freq, "time": "03:30", "weekdays": [0, 4], "day_of_month": 15}
            xml = scheduler.build_xml(conf, r"C:\Program Files\Rokkie\Rokkie.exe", "--autoclean")
            doc = md.parseString(xml.split("?>", 1)[1])
            self.assertIn("--autoclean", doc.toxml())


class MiscTests(unittest.TestCase):
    def test_tweaks_wellformed(self):
        ids = [t.id for t in tweaks.TWEAKS]
        self.assertEqual(len(ids), len(set(ids)))
        for t in tweaks.TWEAKS:
            self.assertIn(t.group, tweaks.GROUPS)
            self.assertTrue(t.parts, t.id)

    def test_startup_approval(self):
        self.assertEqual(startup.approval_bytes(True)[0], 2)
        self.assertEqual(startup.approval_bytes(False)[0], 3)
        self.assertEqual(len(startup.approval_bytes(False)), 12)

    def test_config_roundtrip(self):
        p = os.path.join(tempfile.mkdtemp(), "c.json")
        c = Config(__import__("pathlib").Path(p))
        c.set("theme", "light")
        c.add_history("auto", 2048, 3, 0)
        c2 = Config(__import__("pathlib").Path(p))
        self.assertEqual(c2.get("theme"), "light")
        self.assertEqual(c2.get("stats")["total_freed"], 2048)
        self.assertEqual(c2.get("autoclean")["frequency"], "daily")   # вложенные значения по умолчанию

    def test_helpers(self):
        self.assertEqual(human_size(0), "0 Б")
        self.assertEqual(human_size(1536), "1.5 КБ")
        self.assertEqual(decode(b"S\x00f\x00c\x00"), "Sfc")


if __name__ == "__main__":
    unittest.main()
