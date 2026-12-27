"""Regression tests for offline dependencies and conservative storage cleanup."""
import base64
import gzip
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from minem.export_storage import reclaim_export
from minem.html_dependencies import audit_dependency_closure
from minem.offline_bundle import OfflineBundle, validate_offline_package
from scripts import maintain_runtime_data as maintenance


class StorageRegression(unittest.TestCase):
    def test_zip_must_match_before_removing_expanded_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "html"
            root.mkdir()
            archive = root.parent / "report.zip"
            (root / "index.html").write_bytes(b"original")
            (root / "minem-export-manifest.json").write_bytes(b"{}")
            with zipfile.ZipFile(archive, "w") as z:
                for page in root.iterdir():
                    z.write(page, page.name)
            (root / "index.html").write_bytes(b"modified")
            with self.assertRaises(ValueError):
                reclaim_export(root, archive)
            self.assertTrue(root.is_dir())
            (root / "index.html").write_bytes(b"original")
            self.assertEqual(reclaim_export(root, archive), 10)
            self.assertFalse(root.exists())
            self.assertTrue(archive.is_file())

    def test_preview_and_lazy_media_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            previews = {"slide1": '<video poster="a.png" src="b.mp4"></video>'}
            data = base64.b64encode(gzip.compress(json.dumps(previews).encode())).decode()
            (root / "index.html").write_text(
                '<div class="slide" data-slide-key="slide1"><img data-pitch-src="c.png">'
                '<iframe class="partner-material-frame" data-src="demo/p.html"></iframe></div>'
                '<script id="pitch-material-previews" data-encoding="gzip">' +
                json.dumps({"gzip": data}) + '</script><p>Next</p>')
            missing = audit_dependency_closure(root)["missing"]
            self.assertEqual({item["resolved"] for item in missing}, {"demo/a.png", "demo/b.mp4", "c.png"})

    def test_nested_documents_keep_their_images(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "in" / "upload"
            source.mkdir(parents=True)
            (source / "pic.png").write_bytes(b"test")
            (source / "index.html").write_text('<iframe srcdoc="&lt;img src=&quot;pic.png&quot;&gt;"></iframe>')
            bundle = OfflineBundle(root / "in", root / "out", excluded=lambda _: False)
            page = bundle.add(source / "index.html")
            validate_offline_package(root / "out")
            self.assertEqual(page.with_name("pic.png").read_bytes(),b"test")

    def test_success_history_and_cross_batch_references_are_protected(self):
        with tempfile.TemporaryDirectory() as tmp, sqlite3.connect(":memory:") as db:
            root = Path(tmp)
            key = "import-20260101-030405-aaaa"
            item = {"id":key, "created_at":1}
            db.execute("create table import_tasks(upload_id text, status text, updated_at integer)")
            db.execute("insert into import_tasks values(?, 'success', 1)",(key,))
            with patch.multiple(maintenance, EXTRACTED=root, UPLOADS=root, RUNTIME_ROOT=root):
                self.assertFalse(maintenance.eligible_batch(db,item,10))
                db.execute("update import_tasks set status='failed'")
                self.assertTrue(maintenance.eligible_batch(db,item,10))
                (root / "other.html").write_text(f'<img src="/extracted/{key}/a.png">')
                self.assertFalse(maintenance.eligible_batch(db,item,10))


if __name__ == "__main__":
    unittest.main()
