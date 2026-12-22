import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from drill import snapshot, rehearse, DB, META

class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=self.root/"data #1.db"
        self.out=self.root/"pack"
        self.writer=sqlite3.connect(self.db)
        self.addCleanup(self.writer.close)
        self.writer.executescript("""
          PRAGMA journal_mode=WAL;
          CREATE TABLE jobs(id INTEGER PRIMARY KEY);
          CREATE TABLE events(job INTEGER REFERENCES jobs(id));
          INSERT INTO jobs VALUES(1);
          INSERT INTO events VALUES(1);
        """)

    def save(self):
        return snapshot(self.db,self.out,["jobs","events"])

    def test_wal_recovery_without_source(self):
        self.writer.execute("INSERT INTO jobs VALUES(2)")
        self.writer.commit()
        self.writer.execute("INSERT INTO jobs VALUES(3)")
        self.assertEqual(self.save(),{"jobs":2,"events":1})
        self.writer.close()
        self.db.unlink()
        self.assertEqual(rehearse(self.out)["jobs"],2)

    def test_point_in_time(self):
        self.save()
        self.writer.execute("DELETE FROM events")
        self.writer.commit()
        self.assertEqual(rehearse(self.out)["events"],1)

    def test_foreign_keys(self):
        self.writer.execute("INSERT INTO events VALUES(55)")
        self.writer.commit()
        with self.assertRaisesRegex(ValueError,"foreign"):
            self.save()
        self.assertFalse(self.out.exists())

    def test_lost_bytes(self):
        self.save()
        path=self.out/DB
        path.write_bytes(path.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError,"checksum"):
            rehearse(self.out)

    def test_manifest(self):
        self.save()
        path=self.out/META
        doc=json.loads(path.read_text())
        doc["rows"]["jobs"]=44
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError,"counts"):
            rehearse(self.out)
        path.write_text("{}")
        with self.assertRaisesRegex(ValueError,"manifest"):
            rehearse(self.out)

    def test_no_overwrite(self):
        self.out.mkdir()
        (self.out/DB).write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.save()
        self.assertEqual((self.out/DB).read_bytes(),b"existing")

    def test_missing_source(self):
        path=self.root/"missing"
        with self.assertRaises(ValueError):
            snapshot(path,self.out,["jobs"])
        self.assertFalse(path.exists())

    def test_table_selection(self):
        for name in ("missing","bad-name","", 'a"'):
            with self.assertRaises(ValueError):
                snapshot(self.db,self.out,[name])
            self.assertFalse(self.out.exists())

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            snapshot(self.db,self.out,["jobs"],timeout=-1)
        self.assertFalse(self.out.exists())

if __name__=="__main__":
    unittest.main()

