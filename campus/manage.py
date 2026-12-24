"""Purpose: runs the campus portal command-line setup and worker tasks.
This file is the control entry point for database initialization, account creation, worker loops, and the local web server.
It is responsible for setup commands, account creation, and running the accounting worker.
"""

import argparse
import getpass
import re
import sqlite3
import time
from . import create_app
from .db import get_db
from .engine import audit, tick
from .views import password_hash
from .network import NetworkError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['init','create-admin','create-student','worker','serve'])
    parser.add_argument('--username')
    parser.add_argument('--name')
    parser.add_argument('--plan', type=int, default=1)
    args = parser.parse_args()
    try:
        app = create_app()
    except (RuntimeError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'Startup failed: {exc}\n')
    with app.app_context():
        db = get_db()
        if args.command == 'init':
            db.execute("INSERT OR IGNORE INTO plans(id,name,download,upload,quota,period,policy,description) VALUES(1,'Campus Essential',2000,1000,50000000,'daily','block','Focused study and everyday browsing'),(2,'Campus Plus',10000,5000,1000000000,'monthly','throttle','Room for research, lectures and more')")
            db.commit()
            print('Database initialized; no accounts or traffic records fabricated.')
        elif args.command.startswith('create-'):
            username = (args.username or input('Username: ')).strip()
            name = (args.name or input('Full name: ')).strip()
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',username) or not 1 <= len(name) <= 100:
                raise SystemExit('Invalid username or full name')
            password = getpass.getpass('Password (12–72 bytes): ')
            if password != getpass.getpass('Confirm password: '):
                raise SystemExit('Passwords do not match')
            role = args.command.split('-')[1]
            if role == 'student' and not db.execute('SELECT 1 FROM plans WHERE id=? AND active=1', (args.plan,)).fetchone():
                raise SystemExit('Choose an active plan. Run init first to create starter plans.')
            try:
                db.execute('INSERT INTO users(username,name,password,role,plan_id) VALUES(?,?,?,?,?)',
                           (username,name,password_hash(password),role,args.plan if role=='student' else None))
            except (ValueError, sqlite3.IntegrityError) as exc:
                raise SystemExit('Username already exists.' if isinstance(exc, sqlite3.IntegrityError) else str(exc)) from None
            audit(db,'setup','account_created',username)
            db.commit()
            print('Account created.')
        elif args.command == 'worker':
            reported_outage = False
            while True:
                try:
                    db.execute('BEGIN IMMEDIATE')
                    tick(db,app.extensions['controller'],app.config['IDLE_TIMEOUT'],app.config['ABSOLUTE_TIMEOUT'])
                    db.commit()
                    reported_outage = False
                except NetworkError as exc:
                    db.execute("DELETE FROM configuration WHERE key='last_accounting'")
                    if not reported_outage:
                        audit(db,'worker','enforcement_error',str(exc))
                        print(str(exc),flush=True)
                        reported_outage = True
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
                time.sleep(1)
        elif args.command == 'serve':
            from waitress import serve
            proxy_options = {}
            if app.config['TRUST_LOCAL_PROXY']:
                proxy_options.update(trusted_proxy='127.0.0.1', trusted_proxy_headers={'x-forwarded-proto'})
            serve(app, host='127.0.0.1', port=8000, threads=4,
                  max_request_body_size=app.config['MAX_CONTENT_LENGTH'], **proxy_options)


if __name__ == '__main__':
    main()
