"""Purpose: manages the SQLite database connection and schema setup.
This file opens the portal database, enables WAL mode, and ensures the schema is initialized with the expected tables and migration columns.
It is responsible for database access and schema initialization for sessions, users, plans, and usage records.
"""

import sqlite3
from contextlib import closing
from pathlib import Path
from flask import current_app, g


def connect(path):
    db = sqlite3.connect(path, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA journal_mode=WAL')
    return db


def get_db():
    if 'db' not in g:
        g.db = connect(current_app.config['DATABASE'])
    return g.db


def init_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db, db:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 3:
            raise RuntimeError('Database schema is newer than this application')
        if version == 3:
            return
        db.executescript('BEGIN IMMEDIATE;\n' + Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
        if db.execute('PRAGMA user_version').fetchone()[0] == 3:
            return
        # Additive migration for early local installations; never drops usage data.
        additions={'plans':{'throttle_download':'INTEGER NOT NULL DEFAULT 500','throttle_upload':'INTEGER NOT NULL DEFAULT 500'},
                   'sessions':{'sampled_at':'REAL NOT NULL DEFAULT 0','upload_mbps':'REAL','download_mbps':'REAL'}}
        for table,columns in additions.items():
            existing={r['name'] for r in db.execute(f'PRAGMA table_info({table})')}
            for name,definition in columns.items():
                if name not in existing:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
        # Rebuild derived quota balances from the preserved, timestamped traffic history.
        db.execute('DELETE FROM quota_periods')
        for date_format in ('%Y-%m-%d', '%Y-%m'):
            db.execute('''INSERT INTO quota_periods(user_id,period_key,upload,download)
                          SELECT s.user_id,strftime(?,r.at,'unixepoch'),sum(r.upload),sum(r.download)
                          FROM usage_records r JOIN sessions s ON s.id=r.session_id GROUP BY 1,2''', (date_format,))
        db.execute('PRAGMA user_version=3')
