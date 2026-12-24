"""Purpose: checks resilience around session and schema edge cases.
This file protects against controller outages, stale sessions, and schema reinitialization issues that could silently lose accounting data.
It is responsible for validating final-byte accounting and graceful failure behavior.
"""

import bcrypt
from campus import create_app
from campus.db import connect
from campus.engine import end,tick
from conftest import login,post,get


def test_final_bytes_after_session_revoke_are_collected(system):
    app,ctl=system;c=app.test_client();login(c);sid=ctl.clients[0]['id']
    ctl.counters[str(sid)]=dict(up=100,down=200)
    with connect(app.config['DATABASE']) as db:
        db.execute('BEGIN IMMEDIATE');tick(db,ctl)
        end(db,sid,'terminated')
        ctl.counters[str(sid)]=dict(up=120,down=240)
        tick(db,ctl)
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT sum(upload+download) FROM usage_records').fetchone()[0]==360
        tick(db,ctl)
        assert db.execute('SELECT sum(upload+download) FROM usage_records').fetchone()[0]==360


def test_admin_live_sees_recent_block(system):
    app,ctl=system;s=app.test_client();a=app.test_client();login(s);sid=ctl.clients[0]['id']
    login(a,role='admin',username='admin',ip='10.20.30.2')
    ctl.counters[str(sid)]=dict(up=0,down=21000000)
    with connect(app.config['DATABASE']) as db:
        db.execute('BEGIN IMMEDIATE');tick(db,ctl)
    data=get(a,'/api/live',ip='10.20.30.2').json
    assert data['clients'][0]['status']=='quota_exhausted'
    assert data['clients'][0]['download_mbps'] is None


def test_http_post_refused_outside_test_mode(tmp_path):
    app=create_app(dict(SECRET_KEY='test-key-only',OFFLINE=True,DATABASE=str(tmp_path/'a.sqlite')))
    c=app.test_client()
    assert c.post('/student/login',data={'username':'anything'}).status_code==400


def test_reset_password_revokes_student_and_hashes(system):
    app,ctl=system;s=app.test_client();a=app.test_client();login(s);login(a,role='admin',username='admin',ip='10.20.30.2')
    post(a,'/admin/action/reset_password',dict(id=1,password='a-new-valid-password'),ip='10.20.30.2')
    assert ctl.clients==[]
    with connect(app.config['DATABASE']) as db:
        stored=db.execute('SELECT password FROM users WHERE id=1').fetchone()[0]
        assert bcrypt.checkpw(b'a-new-valid-password',stored)


def test_schema_reinitialization_preserves_records(system):
    app,ctl=system
    from campus.db import init_db
    from campus.engine import used
    login(app.test_client())
    ctl.counters[str(ctl.clients[0]['id'])] = dict(up=10, down=20)
    with connect(app.config['DATABASE']) as db:
        tick(db, ctl)
        db.execute('DELETE FROM quota_periods WHERE length(period_key)=7')
        db.execute('PRAGMA user_version=2')
    init_db(app.config['DATABASE'])
    init_db(app.config['DATABASE'])
    with connect(app.config['DATABASE']) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM users').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM usage_records').fetchone()[0]==1
        assert used(db, 1, 'monthly') == dict(upload=10, download=20)


def test_admin_can_save_and_revoke_during_controller_outage(system):
    app, ctl = system
    student, admin = app.test_client(), app.test_client()
    assert login(student).status_code == 302
    sid = ctl.clients[0]['id']
    ctl.fail = True
    assert login(admin, role='admin', username='admin').status_code == 302
    post(admin, '/admin/action/settings', {'notice': 'Lab maintenance'})
    assert b'Lab maintenance' in get(admin, '/admin/settings').data
    post(admin, '/admin/action/terminate', {'id': sid})
    assert b'Changes saved. The gateway is unavailable.' in get(admin, '/admin/sessions').data
    assert get(student, '/api/live').json['clients'][0]['status'] == 'terminated'
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT state FROM sessions WHERE id=?', (sid,)).fetchone()['state'] == 'terminated'
        assert db.execute("SELECT 1 FROM configuration WHERE key='last_accounting'").fetchone() is None
        ctl.fail = False
        tick(db, ctl)
    assert not ctl.clients


def test_ended_student_api_access_is_bounded(system):
    app, ctl = system
    student = app.test_client()
    assert login(student).status_code == 302
    with connect(app.config['DATABASE']) as db:
        end(db, ctl.clients[0]['id'], 'password_reset')
    assert get(student, '/api/live').status_code == 401
