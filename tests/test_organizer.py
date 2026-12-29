import tempfile
from pathlib import Path
import unittest
import subprocess
import sys
import os
import organizer as o

class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)
        self.inp,self.out,self.logs=[p/n for n in ("input","output","reports")]
        for folder in (self.inp,self.out,self.logs): folder.mkdir()
        for d in o.ALLOWED_TOP_FOLDERS: (self.out/d).mkdir()
    def file(self,name,content="fictional"):
        p=self.inp/name; p.write_text(content); return p
    def scan(self,copy=False,age=0):
        return o.scan(self.inp,self.out,self.logs,copy,age)
    def test_generic_categories(self):
        self.assertEqual(o.classify("document_draft.txt").folder,"drafts")
        self.assertEqual(o.classify("event_outline.pdf").folder,"event-guides")
        self.assertEqual(o.classify("reference_guide.pdf").folder,"references")
    def test_unknown_and_conflicting(self):
        self.assertEqual(o.classify("unknown.pdf").kind,"review")
        self.assertEqual(o.classify("reference_guide_event_outline.pdf").kind,"review")
    def test_preview(self):
        f=self.file("document_draft.txt")
        self.assertEqual(self.scan()[0]["Decision"],"WOULD_COPY")
        self.assertTrue(f.exists())
        self.assertFalse((self.out/"drafts"/f.name).exists())
    def test_copy_dedupe_collision(self):
        f=self.file("document_draft.txt","version one")
        self.assertEqual(self.scan(True)[0]["Decision"],"COPIED")
        self.assertEqual(self.scan(True)[0]["Decision"],"DUPLICATE_SAME_CONTENT")
        f.write_text("version two")
        self.assertEqual(self.scan(True)[0]["Decision"],"COPIED")
        self.assertEqual((self.out/"drafts"/f.name).read_text(),"version one")
        self.assertEqual(len(list((self.out/"drafts").iterdir())),2)
        self.assertEqual(f.read_text(),"version two")
    def test_ambiguous_retained_and_escaped_report(self):
        f=self.file("unknown&sample.txt")
        self.assertEqual(self.scan(True)[0]["Decision"],"REVIEW")
        self.assertTrue(f.exists())
        self.assertIn("unknown&amp;sample.txt",(self.logs/"LATEST_REPORT.html").read_text())
    def test_csv_formula_escape(self):
        self.file("=formula.txt")
        self.scan()
        self.assertIn("'=formula.txt",(self.logs/"pending_review.csv").read_text(encoding="utf-8-sig"))
    def test_age_gate(self):
        self.file("document_draft.txt")
        self.assertEqual(self.scan(True,90)[0]["Decision"],"WAITING_DOWNLOAD")
    def test_in_progress_and_hidden_skipped(self):
        self.file("document_draft.pdf.part")
        self.file(".document_draft.txt")
        self.assertEqual(self.scan(True),[])
    def test_overlap_rejected(self):
        with self.assertRaises(ValueError): o.scan(self.inp,self.inp,self.logs)
    def test_invalid_category(self):
        with self.assertRaises(ValueError): o.validate_relative_folder("../outside",self.out)
    def test_no_overwrite_race(self):
        f=self.file("document_draft.txt")
        target=self.out/"drafts"/f.name
        target.write_text("existing")
        with self.assertRaises(FileExistsError): o.confirmed_copy(f,target,o.sha256(f))
        self.assertEqual(target.read_text(),"existing")
        self.assertTrue(f.exists())
    def test_symlinks_not_followed(self):
        f=self.file("document_draft.txt")
        outside=Path(self.temp.name)/"outside"; outside.mkdir()
        dest=self.out/"drafts"; dest.rmdir()
        try:
            dest.symlink_to(outside,target_is_directory=True)
        except (OSError,NotImplementedError) as exc:
            self.skipTest(f"Symlink creation unavailable: {type(exc).__name__}")
        self.assertEqual(self.scan(True)[0]["Decision"],"ERROR")
        self.assertFalse((outside/f.name).exists())
    def test_cli_preview_copy(self):
        self.file("event_outline.txt")
        cmd=[sys.executable,str(Path(o.__file__)),"--input",str(self.inp),"--output",str(self.out),
            "--reports",str(self.logs),"--min-age","0"]
        self.assertIn("WOULD_COPY",subprocess.check_output(cmd,text=True))
        self.assertIn("COPIED",subprocess.check_output(cmd+["--copy"],text=True))
        self.assertTrue((self.out/"event-guides"/"event_outline.txt").is_file())
