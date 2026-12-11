"""The metrology bench and test press can start from separate SQLite files."""

import hashlib
import json
from pathlib import Path
import re
import sqlite3


class Refused(ValueError):
    """An operator request that cannot be committed."""


def packed(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def seal(data):
    return hashlib.sha256(packed(data).encode()).hexdigest()


def identity(value, label='identifier'):
    if not isinstance(value, str) or re.fullmatch(r'[A-Za-z0-9_-]{1,42}', value) is None:
        raise Refused(f'invalid {label}')
    return value


def count(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Refused(f'{label} must be an integer between {minimum} and {maximum}')
    return value


def find(db, sql, *args):
    data = db.execute(sql, args).fetchone()
    if data is None:
        raise Refused('no record for the requested identifier')
    return data


SCHEMA = '''
CREATE TABLE IF NOT EXISTS rings (name TEXT PRIMARY KEY, width INTEGER NOT NULL, basis TEXT);
CREATE TABLE IF NOT EXISTS pieces (ring TEXT REFERENCES rings(name), part TEXT, fingerprint TEXT,
  receipt TEXT NOT NULL, PRIMARY KEY(ring, part));
CREATE TABLE IF NOT EXISTS bins (ring TEXT REFERENCES rings(name), side TEXT, slot INTEGER, amplitude INTEGER,
  part TEXT NOT NULL, PRIMARY KEY(ring, side, slot), FOREIGN KEY(ring, part) REFERENCES pieces(ring, part));
CREATE TABLE IF NOT EXISTS press_tapes (name TEXT PRIMARY KEY, body TEXT NOT NULL, stamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stations (name TEXT PRIMARY KEY, tape TEXT NOT NULL REFERENCES press_tapes(name),
  physical INTEGER NOT NULL, origin INTEGER NOT NULL, hand INTEGER NOT NULL, epoch INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS index_changes (station TEXT REFERENCES stations(name), epoch INTEGER,
  body TEXT NOT NULL, PRIMARY KEY(station, epoch));
CREATE TABLE IF NOT EXISTS impressions (station TEXT REFERENCES stations(name), operation TEXT,
  serial INTEGER NOT NULL, policy TEXT NOT NULL, body TEXT NOT NULL,
  PRIMARY KEY(station, operation), UNIQUE(station, serial));
'''


def connect(path):
    if path != ':memory:':
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    db.executescript(SCHEMA)
    return db
