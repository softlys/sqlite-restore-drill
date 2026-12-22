from contextlib import closing
from pathlib import Path
import sqlite3
import sys

path = Path(sys.argv[1] if len(sys.argv)>1 else "demo.db")
path.open("xb").close()
with closing(sqlite3.connect(path)) as db:
    db.executescript("""
    CREATE TABLE jobs(id INTEGER PRIMARY KEY, state TEXT);
    CREATE TABLE attempts(job INTEGER REFERENCES jobs(id));
    INSERT INTO jobs VALUES(1,'completed'), (2,'retrying');
    INSERT INTO attempts VALUES(1),(2),(2);
    """)

