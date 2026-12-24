"""Purpose: implements the web routes and business logic for the portal UI.
This file enforces login, session checks, role-based access, and live dashboard data used by student and admin screens.
It is responsible for authentication, RBAC enforcement, quotas, and admin operations.
"""

import functools
import hmac
import re
import secrets
import sqlite3
import time
import bcrypt
from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, session
from .db import get_db
from .engine import audit, end, new_token, tick, token_hash, used
from .network import NetworkError

bp = Blueprint('portal', __name__)
RECENT_SESSION_SECONDS = 120


def sync(db):
    try:
        tick(db, current_app.extensions['controller'], current_app.config['IDLE_TIMEOUT'], current_app.config['ABSOLUTE_TIMEOUT'])
    except NetworkError:
        db.execute("DELETE FROM configuration WHERE key='last_accounting'")
        raise


@bp.before_app_request
def guard():
    if request.endpoint in ('static', 'portal.live'):
        return
    if request.method == 'POST':
        if not request.is_secure and not current_app.testing:
            abort(400, 'Credential and administrative submissions require HTTPS.')
        expected = session.get('csrf')
        if not expected or not hmac.compare_digest(request.form.get('csrf', '').encode(), expected.encode()):
            abort(400, 'This form expired. Reload the page and try again.')
    session.setdefault('csrf', secrets.token_hex(24))
    g.user = g.login = None
    if session.get('token'):
        db = get_db()
        row = db.execute('''SELECT s.*,u.username,u.name,u.role,u.enabled FROM sessions s JOIN users u ON u.id=s.user_id
                          WHERE s.token=? AND s.state='active' ''', (token_hash(session['token']),)).fetchone()
        if row:
            now = time.time()
            if not row['enabled'] or now-row['seen'] >= current_app.config['IDLE_TIMEOUT'] or now-row['started'] >= current_app.config['ABSOLUTE_TIMEOUT'] or row['ip'] != request.remote_addr:
                db.execute('BEGIN IMMEDIATE')
                end(db, row['id'], 'expired')
                try:
                    sync(db)
                except NetworkError:
                    audit(db, 'system', 'enforcement_error', 'Controller unavailable; lease expiry pending')
                db.commit()
                session.clear()
                flash('Your session expired. Sign in again.', 'warning')
            else:
                g.user = row
                g.login = row
                db.execute('UPDATE sessions SET seen=max(seen,?) WHERE id=?', (now, row['id']))
                db.commit()


def role_required(role):
    def decorate(fn):
        @functools.wraps(fn)
        def wrapped(*args, **kwargs):
            if not g.user:
                return redirect(f'/{role}/login')
            if g.user['role'] != role:
                abort(403, 'Your account does not have permission for this page.')
            return fn(*args, **kwargs)
        return wrapped
    return decorate


@bp.app_context_processor
def helpers():
    def size(value):
        value = float(value or 0)
        for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
            if value < 1000 or unit == 'TB':
                return f'{value:,.1f} {unit}'
            value /= 1000
    return dict(csrf=lambda: session.get('csrf', ''), size=size, now=time.time,
                stamp=lambda ts: time.strftime('%d %b %Y, %H:%M UTC', time.gmtime(ts)) if ts else '—',
                offline=current_app.config['OFFLINE'])


@bp.route('/')
def index():
    return redirect('/student/login')


@bp.route('/student/login', defaults={'role':'student'}, methods=['GET', 'POST'])
@bp.route('/admin/login', defaults={'role':'admin'}, methods=['GET', 'POST'])
def login(role):
    if role not in ('student', 'admin'):
        abort(404)
    if request.method == 'GET':
        return render_template('login.html', title='Administrator sign in' if role == 'admin' else 'Connect to campus', role=role)
    db = get_db()
    db.execute('BEGIN IMMEDIATE')
    now = time.time()
    db.execute('DELETE FROM login_attempts WHERE at<?', (now-600,))
    count = db.execute('SELECT count(*) FROM login_attempts WHERE ip=?', (request.remote_addr,)).fetchone()[0]
    if count >= 15:
        db.commit()
        abort(429, 'Too many sign-in attempts. Wait ten minutes.')
    db.execute('INSERT INTO login_attempts VALUES(?,?)', (request.remote_addr, now))
    username = request.form.get('username', '').strip()[:80]
    password = request.form.get('password', '').encode()
    user = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
    # A valid bcrypt dummy hash provides the same expensive path for unknown users.
    if not user and 'dummy_hash' not in current_app.extensions:
        current_app.extensions['dummy_hash'] = bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt())
    stored = user['password'] if user else current_app.extensions['dummy_hash']
    valid = len(password) <= 72 and bcrypt.checkpw(password, stored)
    if not user or not valid or user['role'] != role or not user['enabled'] or user['locked_until'] > now:
        if user and user['role'] == role and user['enabled'] and user['locked_until'] <= now:
            failures = 1 if user['locked_until'] else user['failures'] + 1
            db.execute('UPDATE users SET failures=?,locked_until=? WHERE id=?',
                       (failures, now+300 if failures >= 5 else 0, user['id']))
        audit(db, username or 'unknown', 'login_failed', request.remote_addr)
        db.commit()
        flash('Unable to sign in. Check your credentials or try again later.', 'error')
        return render_template('login.html', title='Sign in', role=role), 401
    try:
        mac = None
        if role == 'student':
            sync(db)  # Collect old counters before replacing a session.
            plan = db.execute('SELECT * FROM plans WHERE id=? AND active=1', (user['plan_id'],)).fetchone()
            if not plan:
                raise NetworkError('No active Internet plan is assigned. Contact your administrator.')
            if sum(used(db, user['id'], plan['period']).values()) >= plan['quota'] and plan['policy'] == 'block':
                raise NetworkError('Your data quota is exhausted. Access returns at the next UTC reset.')
            mac = current_app.extensions['controller'].call('binding', ip=request.remote_addr)['mac']
        for old in db.execute("SELECT id FROM sessions WHERE state='active' AND (user_id=? OR (?='student' AND ip=? AND mac IS NOT NULL))", (user['id'], role, request.remote_addr)).fetchall():
            end(db, old['id'], 'replaced', username)
        token = new_token()
        cur = db.execute('INSERT INTO sessions(token,user_id,ip,mac,started,seen) VALUES(?,?,?,?,?,?)', (token_hash(token), user['id'], request.remote_addr, mac, now, now))
        db.execute('UPDATE users SET failures=0,locked_until=0 WHERE id=?', (user['id'],))
        if role == 'student':
            sync(db)
            if db.execute('SELECT state FROM sessions WHERE id=?', (cur.lastrowid,)).fetchone()['state'] != 'active':
                raise NetworkError('The gateway could not authorize this device. Reconnect and try again.')
        audit(db, username, 'login_success', f'Session {cur.lastrowid}; {request.remote_addr}')
        db.commit()
    except NetworkError as exc:
        # Persist collected bytes; do not leave a failed login active.
        if 'cur' in locals():
            end(db, cur.lastrowid, 'enforcement_failed')
        audit(db, username, 'enforcement_error', str(exc))
        db.commit()
        flash(str(exc), 'error')
        return render_template('login.html', title='Sign in', role=role), 503
    session.clear()
    session.update(token=token, csrf=secrets.token_hex(24))
    return redirect(f'/{role}/dashboard')


@bp.route('/student/logout', defaults={'role':'student'}, methods=['POST'])
@bp.route('/admin/logout', defaults={'role':'admin'}, methods=['POST'])
def logout(role):
    if role not in ('student', 'admin'):
        abort(404)
    if g.login:
        if g.user['role'] != role:
            abort(403, 'Use the sign-out form for your current account.')
        db = get_db()
        db.execute('BEGIN IMMEDIATE')
        try:
            end(db, g.login['id'], 'logout', g.user['username'])
            if role == 'student':
                sync(db)
        except NetworkError:
            end(db, g.login['id'], 'logout', g.user['username'])
            flash('Signed out. Gateway unreachable; access expires within 20 seconds.', 'warning')
        db.commit()
    session.clear()
    return redirect(f'/{role}/login')


@bp.route('/student/dashboard')
@role_required('student')
def student():
    db = get_db()
    plan = db.execute('SELECT p.* FROM plans p JOIN users u ON u.plan_id=p.id WHERE u.id=?', (g.user['user_id'],)).fetchone()
    usage = used(db, g.user['user_id'], plan['period'])
    history = db.execute('SELECT * FROM sessions WHERE user_id=? ORDER BY id DESC LIMIT 10', (g.user['user_id'],)).fetchall()
    health = db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone()
    healthy = not current_app.config['OFFLINE'] and health and time.time()-float(health[0]) < 4
    return render_template('student.html', title='Your connection', plan=plan, usage=usage, history=history, healthy=healthy)


@bp.route('/admin/dashboard')
@bp.route('/admin/<page>')
@role_required('admin')
def admin(page='dashboard'):
    if page not in ('dashboard','users','plans','sessions','analytics','logs','settings'):
        abort(404)
    db = get_db()
    users = db.execute('''SELECT u.id,u.name,u.username,u.role,u.plan_id,u.enabled,p.name AS plan_name,
                         (SELECT coalesce(sum(upload+download),0) FROM sessions s WHERE s.user_id=u.id) AS total
                         FROM users u LEFT JOIN plans p ON p.id=u.plan_id ORDER BY u.id''').fetchall()
    plans = db.execute('SELECT * FROM plans ORDER BY id').fetchall()
    sessions = db.execute('SELECT s.*,u.username,p.name AS plan_name FROM sessions s JOIN users u ON u.id=s.user_id LEFT JOIN plans p ON p.id=u.plan_id ORDER BY s.id DESC LIMIT 100').fetchall()
    logs = db.execute('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100').fetchall()
    stats = dict(users=sum(u['role']=='student' for u in users), active=db.execute("SELECT count(*) FROM sessions WHERE state='active' AND mac IS NOT NULL").fetchone()[0],
                 total=db.execute('SELECT coalesce(sum(upload+download),0) FROM usage_records').fetchone()[0],
                 exhausted=db.execute("SELECT count(*) FROM sessions WHERE state='quota_exhausted' OR throttled=1").fetchone()[0])
    health = db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone()
    return render_template('admin.html', title=page.title(), page=page, users=users, plans=plans, sessions=sessions, logs=logs, stats=stats,
                           healthy=bool(not current_app.config['OFFLINE'] and health and time.time()-float(health[0]) < 4), settings=dict(db.execute('SELECT key,value FROM configuration')))


def text(name, maxlen=100):
    value = request.form.get(name, '').strip()
    if not value or len(value) > maxlen:
        raise ValueError(f'{name.replace("_"," ").title()} must contain 1–{maxlen} characters.')
    return value


def integer(name, low, high):
    value = int(request.form.get(name, ''))
    if not low <= value <= high:
        raise ValueError(f'{name} must be between {low} and {high}.')
    return value


def password_hash(password):
    encoded = password.encode()
    if not 12 <= len(encoded) <= 72:
        raise ValueError('Passwords must be 12–72 bytes long.')
    return bcrypt.hashpw(encoded, bcrypt.gensalt())


@bp.route('/admin/action/<action>', methods=['POST'])
@role_required('admin')
def action(action):
    db = get_db()
    db.execute('BEGIN IMMEDIATE')
    target = {'save_plan': 'plans', 'delete_plan': 'plans', 'settings': 'settings', 'terminate': 'sessions'}.get(action, 'users')
    gateway_error = None
    if action in ('edit_user', 'save_plan'):
        try:
            sync(db)  # Bill pending traffic before changing its plan.
        except NetworkError as exc:
            gateway_error = exc
    db.execute('SAVEPOINT admin_change')
    try:
        if action in ('create_user','edit_user'):
            name = text('name')
            plan_id = integer('plan_id', 1, 1000000)
            if not db.execute('SELECT id FROM plans WHERE id=? AND active=1', (plan_id,)).fetchone():
                raise ValueError('Select an active plan.')
            if action == 'create_user':
                username = text('username', 64)
                if not re.fullmatch(r'[A-Za-z0-9_.-]+', username):
                    raise ValueError('Username may contain letters, digits, dots, dashes and underscores.')
                db.execute("INSERT INTO users(username,name,password,role,plan_id) VALUES(?,?,?,'student',?)", (username, name, password_hash(request.form.get('password','')), plan_id))
            else:
                uid = integer('id', 1, 1000000)
                enabled = int(request.form.get('enabled') == '1')
                result = db.execute("UPDATE users SET name=?,plan_id=?,enabled=? WHERE id=? AND role='student'", (name, plan_id, enabled, uid))
                if not result.rowcount:
                    raise ValueError('Student account no longer exists.')
                if not enabled:
                    for s in db.execute("SELECT id FROM sessions WHERE user_id=? AND state='active'", (uid,)):
                        end(db, s['id'], 'revoked', g.user['username'])
        elif action == 'reset_password':
            uid = integer('id', 1, 1000000)
            result = db.execute("UPDATE users SET password=?,failures=0,locked_until=0 WHERE id=? AND role='student'", (password_hash(request.form.get('password','')),uid))
            if not result.rowcount:
                raise ValueError('Student account no longer exists.')
            for s in db.execute("SELECT id FROM sessions WHERE user_id=? AND state='active'", (uid,)).fetchall():
                end(db, s['id'], 'password_reset', g.user['username'])
        elif action in ('save_plan','delete_plan'):
            pid = integer('id', 1, 1000000) if action == 'delete_plan' or request.form.get('id') else None
            if action == 'delete_plan':
                if not db.execute('DELETE FROM plans WHERE id=?', (pid,)).rowcount:
                    raise ValueError('Plan no longer exists.')
            else:
                name = text('name')
                down, up = integer('download',128,100000), integer('upload',128,100000)
                quota = integer('quota_mb',1,1000000)*1000000
                period, policy = text('period'), text('policy')
                if period not in ('daily','monthly') or policy not in ('block','throttle'):
                    raise ValueError('Choose a valid quota period and policy.')
                throttle_down=integer('throttle_download',128,100000)
                throttle_up=integer('throttle_upload',128,100000)
                if throttle_down>down or throttle_up>up:
                    raise ValueError('Throttle rates must not exceed normal rates.')
                active = int(request.form.get('active') == '1')
                args = (name,down,up,quota,period,policy,request.form.get('description','')[:500],active,throttle_down,throttle_up)
                if pid:
                    result = db.execute('UPDATE plans SET name=?,download=?,upload=?,quota=?,period=?,policy=?,description=?,active=?,throttle_download=?,throttle_upload=? WHERE id=?', (*args,pid))
                    if not result.rowcount:
                        raise ValueError('Plan no longer exists.')
                    if not active:
                        for s in db.execute("SELECT s.id FROM sessions s JOIN users u ON u.id=s.user_id WHERE u.plan_id=? AND s.state='active'", (pid,)):
                            end(db, s['id'], 'revoked', g.user['username'])
                else:
                    db.execute('INSERT INTO plans(name,download,upload,quota,period,policy,description,active,throttle_download,throttle_upload) VALUES(?,?,?,?,?,?,?,?,?,?)', args)
        elif action == 'terminate':
            sid = integer('id', 1, 1000000000)
            if not db.execute("SELECT 1 FROM sessions WHERE id=? AND state='active' AND mac IS NOT NULL", (sid,)).fetchone():
                raise ValueError('Student session is no longer active.')
            end(db, sid, 'terminated', g.user['username'])
        elif action == 'settings':
            db.execute("INSERT OR REPLACE INTO configuration VALUES('notice',?)", (request.form.get('notice','')[:300],))
        else:
            abort(404)
        audit(db, g.user['username'], action, f"Record {request.form.get('id','new')}")
        if gateway_error:
            raise gateway_error
        if action in ('edit_user', 'reset_password', 'save_plan', 'terminate') and not current_app.config['OFFLINE']:
            sync(db)
        db.commit()
        flash('Changes saved.', 'success')
    except (ValueError, sqlite3.IntegrityError) as exc:
        db.execute('ROLLBACK TO admin_change')
        db.commit()
        flash('Validation failed: ' + ('Record is referenced or username/name already exists.' if isinstance(exc, sqlite3.IntegrityError) else str(exc)), 'error')
    except NetworkError as exc:
        # Desired state remains authoritative. Worker retries; leases fail closed.
        audit(db, g.user['username'], 'enforcement_error', str(exc))
        db.commit()
        flash('Changes saved. The gateway is unavailable. Its existing grants expire within 20 seconds.', 'warning')
    return redirect('/admin/' + target)


@bp.route('/api/analytics')
@role_required('admin')
def analytics():
    db = get_db()
    daily = [dict(r) for r in db.execute("SELECT strftime('%Y-%m-%d',at,'unixepoch') AS day,sum(upload) AS upload,sum(download) AS download FROM usage_records GROUP BY day ORDER BY day DESC LIMIT 14")][::-1]
    return jsonify(daily=daily, students=[dict(r) for r in db.execute("SELECT u.username,coalesce(sum(s.upload+s.download),0) AS bytes FROM users u LEFT JOIN sessions s ON s.user_id=u.id WHERE u.role='student' GROUP BY u.id ORDER BY bytes DESC LIMIT 20")],
        plans=[dict(r) for r in db.execute("SELECT p.name,count(u.id) AS count FROM plans p LEFT JOIN users u ON u.plan_id=p.id GROUP BY p.id")],
        sessions=[dict(r) for r in db.execute("SELECT strftime('%Y-%m-%d',started,'unixepoch') AS day,count(*) AS count FROM sessions WHERE mac IS NOT NULL GROUP BY day ORDER BY day DESC LIMIT 14")][::-1],
        exhaustion=[dict(r) for r in db.execute("SELECT strftime('%Y-%m-%d',at,'unixepoch') AS day,count(*) AS count FROM audit_logs WHERE action IN ('session_quota_exhausted','quota_throttled') GROUP BY day ORDER BY day DESC LIMIT 14")][::-1])


@bp.route('/api/captive')
def captive():
    db = get_db()
    row = db.execute("SELECT s.*,u.plan_id FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.ip=? AND s.state='active' AND s.mac IS NOT NULL", (request.remote_addr,)).fetchone()
    health = db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone()
    now = time.time()
    active = bool(not current_app.config['OFFLINE'] and row and health and now-float(health[0]) < 4
                  and now-row['seen'] < current_app.config['IDLE_TIMEOUT']
                  and now-row['started'] < current_app.config['ABSOLUTE_TIMEOUT'])
    response = jsonify({'captive': not active, 'user-portal-url': current_app.config['PORTAL_URL']+'/student/login',
                        **({'seconds-remaining': max(0,int(current_app.config['ABSOLUTE_TIMEOUT']-(now-row['started'])))} if active else {})})
    response.content_type = 'application/captive+json'
    return response


@bp.route('/generate_204')
@bp.route('/hotspot-detect.html')
@bp.route('/connecttest.txt')
@bp.route('/ncsi.txt')
def detection():
    return redirect(current_app.config['PORTAL_URL']+'/student/login')


@bp.route('/api/live')
def live():
    """Read-only snapshot. Automatic polling never extends the idle timeout."""
    db = get_db()
    viewer = db.execute('''SELECT s.*,u.role,u.enabled FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token=? AND s.ip=?''', (token_hash(session.get('token','')), request.remote_addr)).fetchone()
    now = time.time()
    if not viewer or not viewer['enabled'] or now-viewer['started']>=current_app.config['ABSOLUTE_TIMEOUT']:
        return jsonify(error='Session expired. Sign in again.'),401
    if viewer['state'] == 'active' and now-viewer['seen'] >= current_app.config['IDLE_TIMEOUT']:
        return jsonify(error='Session expired. Sign in again.'), 401
    if viewer['state'] != 'active' and (
        viewer['role'] != 'student' or viewer['state'] not in ('quota_exhausted', 'terminated')
        or now-viewer['ended'] >= RECENT_SESSION_SECONDS
    ):
        return jsonify(error='Session ended.'),401
    health=db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone()
    available=bool(not current_app.config['OFFLINE'] and health and time.time()-float(health[0])<4)
    rows=db.execute('''SELECT s.*,u.username,u.name,p.name AS plan_name,p.download AS limit_download,
                    p.upload AS limit_upload,p.throttle_download,p.throttle_upload,p.quota,p.period,p.policy
                    FROM sessions s JOIN users u ON u.id=s.user_id JOIN plans p ON p.id=u.plan_id
                    WHERE u.role='student' AND (s.id=? OR (?='admin' AND (s.state='active' OR s.ended>?)))''',
                    (viewer['id'],viewer['role'],now-RECENT_SESSION_SECONDS)).fetchall()
    clients=[]
    for r in rows:
        quota=used(db,r['user_id'],r['period']); total=sum(quota.values())
        fresh=available and r['state']=='active' and time.time()-r['sampled_at']<4
        clients.append(dict(id=r['id'],username=r['username'],name=r['name'],ip=r['ip'],state=r['state'],
                            throttled=bool(r['throttled']),upload_mbps=r['upload_mbps'] if fresh else None,
                            download_mbps=r['download_mbps'] if fresh else None,consumed=total,
                            upload=quota['upload'],download=quota['download'],remaining=max(0,r['quota']-total),
                            quota=r['quota'],percent=min(100,total*100/r['quota']),period=r['period'],policy=r['policy'],
                            limit_download=r['limit_download'],limit_upload=r['limit_upload'],
                            throttle_download=r['throttle_download'],throttle_upload=r['throttle_upload'],
                            status=(r['state'] if r['state']!='active' else 'unavailable' if not available else
                                    'throttled' if r['throttled'] else 'authorized')))
    return jsonify(at=time.time(),available=available,clients=clients,
                   total=db.execute('SELECT coalesce(sum(upload+download),0) FROM usage_records').fetchone()[0])
