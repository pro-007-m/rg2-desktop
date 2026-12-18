from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import release_cleanup as gc


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.old = self.release("1.9.0")
        self.new = self.release("1.10.0")
        self.payload = self.old / "TwistForge-Desktop-1.9.0"
        self.payload.mkdir()
        (self.payload / "data").mkdir()
        files = {}
        for name in ("RG2.Desktop.exe", "data/index.html", "data/catalog.json"):
            (self.payload / name).write_text(name)
            files[name] = gc.digest(self.payload / name)
        (self.old / "TwistForge-Desktop-1.9.0.payload.json").write_text(json.dumps({
            "version": "1.9.0", "commit": "f"*40, "files":files}))

    def release(self, v, platform="desktop"):
        repo = "twistforge-" + platform
        url = "https://github.com/pro-007-m/" + repo
        directory = self.root / ("twistforge-" + v + "-verified" if platform=="desktop" else v)
        directory.mkdir()
        stem = "TwistForge-" + platform.title() + "-" + v
        meta = {"public":True, "draft":False, "commit":"f"*40, "repository":url,
                "release":url+"/releases/tag/v"+v, "files":[]}
        for suffix in ("-Source.zip", "-Setup-x64.exe" if platform=="desktop" else ".apk"):
            name = stem+suffix
            file = directory/name
            file.write_bytes(name.encode())
            meta["files"].append({"name":name, "bytes":file.stat().st_size,"sha256":gc.digest(file),
                                  "url":url+"/releases/download/v"+v+"/"+name})
        (self.root/(repo+"-"+v+"-published.json")).write_text(json.dumps(meta))
        return directory

    def clean(self):
        gc.cleanup(self.root,"desktop","1.10.0","f"*40,self.new)

    def test_only_retire_old_inventory_and_keep_both_releases(self):
        self.clean()
        self.clean()
        self.assertFalse(self.payload.exists())
        self.assertTrue((self.old/"TwistForge-Desktop-1.9.0-Source.zip").exists())
        self.assertTrue((self.new/"TwistForge-Desktop-1.10.0-Setup-x64.exe").exists())

    def test_changed_files_and_unmanaged_files_prevent_retirement(self):
        extra = self.payload/"notes.txt"
        extra.write_text("custom")
        self.clean()
        self.assertTrue(extra.exists())
        extra.unlink()
        (self.payload/"data/index.html").write_text("custom")
        self.clean()
        self.assertTrue((self.payload/"RG2.Desktop.exe").exists())

    def test_incomplete_or_unverified_publication_is_preserved(self):
        (self.new/"TwistForge-Desktop-1.10.0-Source.zip").write_bytes(b"edited")
        with self.assertRaises(ValueError):
            self.clean()
        self.assertTrue(self.payload.exists())

    def test_mobile_removes_only_a_matching_verification_copy(self):
        mobile = self.release("1.11.0", "mobile")
        apk=mobile/"TwistForge-Mobile-1.11.0.apk"
        dest=self.root/"twistforge-public-verification"
        dest.mkdir()
        (dest/apk.name).write_bytes(b"unexpected")
        gc.cleanup(self.root,"mobile","1.11.0","f"*40,mobile)
        self.assertTrue((dest/apk.name).exists())
        (dest/apk.name).write_bytes(apk.read_bytes())
        gc.cleanup(self.root,"mobile","1.11.0","f"*40,mobile)
        self.assertFalse((dest/apk.name).exists())
        self.assertTrue(apk.exists() and self.payload.exists())


if __name__ == "__main__":
    unittest.main()
