"""Single SQLite write transaction serializes accounting, quotas and policy changes."""
import hashlib
import secrets
import time
from datetime import datetime, timezone


def period_key(period, at=None):
    date = datetime.fromtimestamp(at if at is not None else time.time(), timezone.utc)
    return date.strftime('%Y-%m-%d' if period == 'daily' else '%Y-%m')


def audit(db, actor, action, detail=''):
    db.execute('INSERT INTO audit_logs(at,actor,action,detail) VALUES(?,?,?,?)',
               (time.time(), actor, action, str(detail)[:500]))


def used(db, user_id, period, at=None):
    row = db.execute('SELECT upload,download FROM quota_periods WHERE user_id=? AND period_key=?',
                     (user_id, period_key(period, at))).fetchone()
    return dict(row) if row else dict(upload=0, download=0)


def record_usage(db, session, at, upload, download):
    db.execute('INSERT INTO usage_records(session_id,at,upload,download) VALUES(?,?,?,?)',
               (session['id'], at, upload, download))
    # Every byte belongs to both a UTC day and a UTC month. A plan change
    # selects the applicable balance without losing traffic already recorded.
    db.executemany('''INSERT INTO quota_periods(user_id,period_key,upload,download) VALUES(?,?,?,?)
                      ON CONFLICT(user_id,period_key) DO UPDATE SET upload=upload+excluded.upload,download=download+excluded.download''',
                   [(session['user_id'], period_key(period, at), upload, download) for period in ('daily', 'monthly')])


def end(db, sid, reason, actor='system'):
    row = db.execute("SELECT id FROM sessions WHERE id=? AND state='active'", (sid,)).fetchone()
    if row:
        db.execute('UPDATE sessions SET state=?,ended=? WHERE id=?', (reason, time.time(), sid))
        audit(db, actor, 'session_' + reason, f'Session {sid}')


def tick(db, controller, idle=900, absolute=14400):
    """Caller holds BEGIN IMMEDIATE. Counter deltas and baselines commit together.

    On a controller failure caller must commit any gathered data; leases expire
    within 20 seconds. Never reset cumulative counters on ordinary reconciliation.
    """
    now = time.time()
    snapshot = controller.call('snapshot')
    rows = db.execute('''SELECT s.*,u.enabled,u.role,u.plan_id,p.period,p.quota,p.policy,p.active AS plan_active,
                       p.download AS rate_down,p.upload AS rate_up,p.throttle_download,p.throttle_upload FROM sessions s
                       JOIN users u ON u.id=s.user_id LEFT JOIN plans p ON p.id=u.plan_id
                       WHERE s.state='active' ''').fetchall()
    desired = []
    for s in rows:
        last_activity=s['seen']
        counter = snapshot['counters'].get(str(s['id']))
        if s['role'] == 'student' and counter:
            same = s['epoch'] == snapshot['epoch']
            up = max(0, counter['up'] - (s['up_counter'] if same else 0))
            down = max(0, counter['down'] - (s['down_counter'] if same else 0))
            elapsed = now-s['sampled_at'] if same and s['sampled_at'] else None
            rate_up = up*8/elapsed/1e6 if elapsed and elapsed>0 else None
            rate_down = down*8/elapsed/1e6 if elapsed and elapsed>0 else None
            db.execute('UPDATE sessions SET epoch=?,up_counter=?,down_counter=?,upload=upload+?,download=download+?,sampled_at=?,upload_mbps=?,download_mbps=? WHERE id=?',
                       (snapshot['epoch'], counter['up'], counter['down'], up, down, now, rate_up, rate_down, s['id']))
            if up or down:
                last_activity=now
                db.execute('UPDATE sessions SET seen=? WHERE id=?',(now,s['id']))
                record_usage(db, s, now, up, down)
        reason = None
        if not s['enabled'] or (s['role'] == 'student' and not s['plan_active']):
            reason = 'revoked'
        elif now - last_activity >= idle or now - s['started'] >= absolute:
            reason = 'expired'
        if reason:
            end(db, s['id'], reason)
            continue
        if s['role'] != 'student':
            continue
        total = sum(used(db, s['user_id'], s['period'], now).values())
        exhausted = total >= s['quota']
        if exhausted and s['policy'] == 'block':
            end(db, s['id'], 'quota_exhausted')
            continue
        throttle = int(exhausted)
        if throttle != s['throttled']:
            db.execute('UPDATE sessions SET throttled=? WHERE id=?', (throttle, s['id']))
            audit(db, 'system', 'quota_throttled' if throttle else 'quota_reset', f"User {s['user_id']}")
        desired.append(dict(id=s['id'], ip=s['ip'], mac=s['mac'],
                            download=s['throttle_download'] if throttle else s['rate_down'], upload=s['throttle_upload'] if throttle else s['rate_up']))
    result = controller.call('reconcile', clients=desired)
    for sid in result.get('rejected', []):
        end(db, sid, 'binding_lost')
    # After revocation, collect the final stable counters. Packets forwarded between
    # the initial snapshot and the atomic authorization-set update are billed too.
    ended_rows=db.execute('''SELECT s.* FROM sessions s WHERE s.state!='active'
                            AND s.mac IS NOT NULL AND s.ended>=?''', (now-30,)).fetchall()
    if ended_rows:
        final=controller.call('snapshot')
        for s in ended_rows:
            counter=final['counters'].get(str(s['id']))
            if not counter:
                continue
            same=s['epoch']==final['epoch']
            up=max(0,counter['up']-(s['up_counter'] if same else 0))
            down=max(0,counter['down']-(s['down_counter'] if same else 0))
            db.execute('UPDATE sessions SET epoch=?,up_counter=?,down_counter=?,upload=upload+?,download=download+? WHERE id=?',
                       (final['epoch'],counter['up'],counter['down'],up,down,s['id']))
            if up or down:
                record_usage(db, s, now, up, down)
    if snapshot.get('available',True):
        db.execute("INSERT OR REPLACE INTO configuration VALUES('last_accounting',?)", (str(now),))


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token():
    return secrets.token_urlsafe(32)
