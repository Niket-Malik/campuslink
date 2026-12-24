"""Purpose: exercises the portal authentication and admin flows.
This suite validates the student/admin login experience, role enforcement, CRUD actions, and secure form behavior.
It is responsible for confirming login success/failure, RBAC checks, and HTTPS/CSRF protections.
"""

import time
import pytest
from campus.db import connect
from conftest import login,post,get


def test_auth_rbac_and_logout(system):
    app,controller=system; c=app.test_client()
    assert login(c,password='incorrect').status_code==401
    assert login(c).status_code==302
    assert len(controller.clients)==1
    assert get(c,'/student/dashboard').status_code==200
    assert get(c,'/admin/dashboard').status_code==403
    assert get(c,'/api/analytics').status_code==403
    assert post(c,'/student/logout').status_code==302
    assert controller.clients==[]
    assert get(c,'/student/dashboard').status_code==302


def test_both_login_pages_are_directly_reachable(system):
    app,_=system;c=app.test_client()
    assert get(c,'/admin/login').status_code==200
    assert get(c,'/student/login').status_code==200


def test_disabled_and_expired(system):
    app,_=system;c=app.test_client()
    with connect(app.config['DATABASE']) as db:db.execute('UPDATE users SET enabled=0 WHERE id=1')
    assert login(c).status_code==401
    with connect(app.config['DATABASE']) as db:db.execute('UPDATE users SET enabled=1 WHERE id=1')
    assert login(c).status_code==302
    with connect(app.config['DATABASE']) as db:db.execute('UPDATE sessions SET seen=?',(time.time()-1000,))
    assert get(c,'/student/dashboard').status_code==302


def test_csrf_secure_headers_and_ip_binding(system):
    app,_=system;c=app.test_client();login(c)
    assert c.post('/student/logout',base_url='https://portal.campus.test').status_code==400
    result=get(c,'/student/dashboard')
    assert "frame-ancestors 'none'" in result.headers['Content-Security-Policy']
    assert get(c,'/student/dashboard',ip='10.20.30.101').status_code==302


def test_csrf_rejects_missing_session_and_non_ascii_tokens(system):
    app, _ = system
    client = app.test_client()
    assert client.post('/student/login', data={'csrf': 'missing'}, base_url='https://portal.campus.test').status_code == 400
    get(client, '/student/login')
    assert client.post('/student/login', data={'csrf': 'é'}, base_url='https://portal.campus.test').status_code == 400


def test_account_lockout(system):
    app,_=system;c=app.test_client()
    for _ in range(5): assert login(c,password='wrong').status_code==401
    assert login(c).status_code==401


def test_failed_attempt_during_cooldown_does_not_extend_lock(system):
    app, _ = system
    client = app.test_client()
    for _ in range(5):
        assert login(client, password='wrong').status_code == 401
    with connect(app.config['DATABASE']) as db:
        before = db.execute('SELECT locked_until FROM users WHERE id=1').fetchone()[0]
    assert login(client, password='wrong').status_code == 401
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT locked_until FROM users WHERE id=1').fetchone()[0] == before
        db.execute('UPDATE users SET locked_until=? WHERE id=1', (time.time() - 1,))
    assert login(client, password='wrong').status_code == 401
    assert login(client).status_code == 302


def test_captive_state_and_detection(system):
    app, _ = system
    client = app.test_client()
    response = get(client, '/api/captive')
    assert response.content_type == 'application/captive+json'
    assert response.json == {'captive': True, 'user-portal-url': 'https://portal.campus.test/student/login'}
    for probe in ('/generate_204', '/hotspot-detect.html', '/connecttest.txt', '/ncsi.txt'):
        assert get(client, probe).location == 'https://portal.campus.test/student/login'
    assert login(client).status_code == 302
    assert get(client, '/api/captive').json['captive'] is False
    assert get(client, '/api/captive', ip='10.20.30.101').json['captive'] is True


def test_unknown_user_and_role_confusion(system):
    app,ctl=system;c=app.test_client()
    assert login(c,username='nobody').status_code==401
    assert login(c,role='admin').status_code==401
    assert ctl.clients==[]


@pytest.mark.parametrize('page',['dashboard','users','plans','sessions','analytics','logs','settings'])
def test_admin_pages_and_no_network_grant(system,page):
    app,ctl=system;c=app.test_client()
    assert login(c,role='admin',username='admin').status_code==302
    assert ctl.clients==[]
    assert get(c,'/admin/'+page).status_code==200


def test_admin_login_does_not_end_student_on_same_ip(system):
    app,ctl=system;s=app.test_client();a=app.test_client()
    login(s)
    sid=ctl.clients[0]['id']
    login(a,role='admin',username='admin')
    assert len(ctl.clients)==1 and ctl.clients[0]['id']==sid
    assert get(s,'/student/dashboard').status_code==200


def test_admin_crud(system):
    app,ctl=system;c=app.test_client();login(c,role='admin',username='admin')
    data=dict(name='Research',download='10000',upload='3000',quota_mb='50',period='monthly',policy='throttle',active='1',throttle_download='500',throttle_upload='500')
    assert post(c,'/admin/action/save_plan',data).status_code==302
    with connect(app.config['DATABASE']) as db:
        plan=db.execute("SELECT * FROM plans WHERE name='Research'").fetchone();assert plan['quota']==50000000
    assert post(c,'/admin/action/create_user',dict(name='New Student',username='new',password='long-password-value',plan_id=plan['id'])).status_code==302
    with connect(app.config['DATABASE']) as db:
        u=db.execute("SELECT * FROM users WHERE username='new'").fetchone();assert u
    post(c,'/admin/action/edit_user',dict(id=u['id'],name='Edited Student',plan_id=1,enabled=0))
    post(c,'/admin/action/reset_password',dict(id=u['id'],password='different-password'))
    post(c,'/admin/action/delete_plan',dict(id=plan['id']))
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT name,enabled FROM users WHERE id=?',(u['id'],)).fetchone()['name']=='Edited Student'
        assert not db.execute('SELECT * FROM plans WHERE id=?',(plan['id'],)).fetchone()


def test_validation_and_plan_foreign_key(system):
    app,_=system;c=app.test_client();login(c,role='admin',username='admin')
    post(c,'/admin/action/delete_plan',dict(id=1))
    post(c,'/admin/action/create_user',dict(name='Invalid',username="a';DROP TABLE users;--",password='long-password',plan_id=1))
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT count(*) FROM users').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM plans').fetchone()[0]==1


def test_plan_change_and_termination(system):
    app,ctl=system;s=app.test_client();a=app.test_client();login(s);login(a,role='admin',username='admin',ip='10.20.30.2')
    with connect(app.config['DATABASE']) as db:
        db.execute("INSERT INTO plans(id,name,download,upload,quota,period,policy) VALUES(2,'Plus',10000,5000,50000000,'daily','block')")
    post(a,'/admin/action/edit_user',dict(id=1,name='Student A',plan_id=2,enabled=1),ip='10.20.30.2')
    assert ctl.clients[0]['download']==10000
    post(a,'/admin/action/terminate',dict(id=ctl.clients[0]['id']),ip='10.20.30.2')
    assert ctl.clients==[]
    assert get(s,'/api/live').json['clients'][0]['status']=='terminated'


def test_offline_refuses_student(tmp_path):
    from campus import create_app
    from campus.views import password_hash
    app=create_app(dict(TESTING=True,OFFLINE=True,DATABASE=str(tmp_path/'offline.sqlite')))
    with connect(app.config['DATABASE']) as db:
        db.execute("INSERT INTO users(username,name,password,role) VALUES('student-a','A',?,'student')",(password_hash('correct-password'),))
    assert login(app.test_client()).status_code==503


def test_offline_does_not_claim_accounting_health(tmp_path):
    from campus import create_app
    from campus.engine import tick
    app=create_app(dict(TESTING=True,OFFLINE=True,DATABASE=str(tmp_path/'offline.sqlite')))
    with connect(app.config['DATABASE']) as db:
        db.execute('BEGIN IMMEDIATE');tick(db,app.extensions['controller'])
        assert db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone() is None


def test_controller_outage_does_not_authenticate(system):
    app,ctl=system;ctl.fail=True
    assert login(app.test_client()).status_code==503
    with connect(app.config['DATABASE']) as db:
        assert db.execute("SELECT count(*) FROM sessions WHERE state='active'").fetchone()[0]==0


def test_ip_rate_limit(system):
    app,_=system;c=app.test_client()
    for _ in range(15): assert login(c,password='bad').status_code==401
    assert login(c).status_code==429
