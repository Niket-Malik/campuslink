"""Purpose: verifies the accounting engine and quota system.
This test file checks that byte deltas, quota exhaustion, and session expiry are tracked correctly across live and simulated traffic updates.
It is responsible for asserting usage accumulation, throttling, and session expiration logic.
"""

import time
from campus.db import connect
from campus.engine import tick,period_key,used
from conftest import login,get


def sample(app,ctl):
    with connect(app.config['DATABASE']) as db:
        db.execute('BEGIN IMMEDIATE');tick(db,ctl)


def test_deltas_rates_and_no_double_counting(system):
    app,ctl=system;c=app.test_client();login(c);sid=ctl.clients[0]['id']
    ctl.counters[str(sid)]=dict(up=1000000,down=2000000);sample(app,ctl)
    with connect(app.config['DATABASE']) as db:
        s=db.execute('SELECT * FROM sessions').fetchone();assert s['upload_mbps'] is None
        db.execute('UPDATE sessions SET sampled_at=? WHERE id=?',(time.time()-1,sid))
    ctl.counters[str(sid)]=dict(up=1250000,down=2500000);sample(app,ctl)
    live=get(c,'/api/live').json['clients'][0]
    assert live['consumed']==3750000
    assert 1<live['upload_mbps']<3 and 2<live['download_mbps']<5
    sample(app,ctl)
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT sum(upload+download) FROM usage_records').fetchone()[0]==3750000


def test_block_and_live_feedback(system):
    app,ctl=system;c=app.test_client();login(c);sid=ctl.clients[0]['id']
    ctl.counters[str(sid)]={'up':1000,'down':21000000};sample(app,ctl)
    assert ctl.clients==[]
    r=get(c,'/api/live');assert r.status_code==200
    assert r.json['clients'][0]['status']=='quota_exhausted'
    assert r.json['clients'][0]['remaining']==0
    assert login(c).status_code==503


def test_throttle_and_period_reset(system):
    app,ctl=system;c=app.test_client()
    with connect(app.config['DATABASE']) as db:db.execute("UPDATE plans SET policy='throttle',throttle_download=500,throttle_upload=256")
    login(c);sid=ctl.clients[0]['id'];ctl.counters[str(sid)]={'up':0,'down':21000000};sample(app,ctl)
    assert ctl.clients[0]['download']==500 and ctl.clients[0]['upload']==256
    with connect(app.config['DATABASE']) as db:
        db.execute("UPDATE quota_periods SET period_key='1999-01-01' WHERE length(period_key)=10")
    sample(app,ctl)
    assert ctl.clients[0]['download']==5000


def test_worker_restart_and_controller_epoch(system):
    app,ctl=system;c=app.test_client();login(c);sid=ctl.clients[0]['id']
    ctl.counters[str(sid)]={'up':10,'down':20};sample(app,ctl)
    # New DB connection represents worker restart; baseline survives.
    sample(app,ctl)
    ctl.epoch='controller-restarted';ctl.counters[str(sid)]={'up':5,'down':7};sample(app,ctl)
    with connect(app.config['DATABASE']) as db:
        row=db.execute('SELECT upload,download FROM sessions').fetchone()
        assert tuple(row)==(15,27)
        assert sum(used(db, 1, 'daily').values()) == 42
        assert sum(used(db, 1, 'monthly').values()) == 42


def test_plan_period_change_retains_usage(system):
    app, ctl = system
    student = app.test_client()
    login(student)
    sid = ctl.clients[0]['id']
    ctl.counters[str(sid)] = dict(up=100, down=200)
    sample(app, ctl)
    with connect(app.config['DATABASE']) as db:
        db.execute("UPDATE plans SET period='monthly' WHERE id=1")
    assert get(student, '/api/live').json['clients'][0]['consumed'] == 300
    admin = app.test_client()
    login(admin, role='admin', username='admin')
    assert get(admin, '/api/analytics').json['students'][0]['bytes'] == 300


def test_two_clients_independent(system):
    app,ctl=system;a=app.test_client();b=app.test_client();login(a);login(b,username='student-b',ip='10.20.30.101')
    assert len(ctl.clients)==2
    x,y=ctl.clients
    ctl.counters={str(x['id']):dict(up=10,down=100),str(y['id']):dict(up=20,down=200)};sample(app,ctl)
    assert get(a,'/api/live').json['clients'][0]['consumed']==110
    assert get(b,'/api/live',ip='10.20.30.101').json['clients'][0]['consumed']==220


def test_polling_does_not_extend_idle_and_stale_is_unavailable(system):
    app,ctl=system;c=app.test_client();login(c)
    with connect(app.config['DATABASE']) as db:
        db.execute('UPDATE sessions SET seen=?',(time.time()-100,))
        before=db.execute('SELECT seen FROM sessions').fetchone()[0]
        db.execute("UPDATE configuration SET value=? WHERE key='last_accounting'",(str(time.time()-30),))
    data=get(c,'/api/live').json
    assert not data['available'] and data['clients'][0]['download_mbps'] is None
    with connect(app.config['DATABASE']) as db:assert db.execute('SELECT seen FROM sessions').fetchone()[0]==before


def test_quota_calendar_boundaries():
    from datetime import datetime,timezone
    ts=datetime(2026,12,1,tzinfo=timezone.utc).timestamp()
    assert period_key('daily',ts-1)=='2026-11-30'
    assert period_key('monthly',ts-1)=='2026-11'
    assert period_key('monthly',ts)=='2026-12'


def test_real_traffic_extends_idle_but_not_absolute_timeout(system):
    app,ctl=system;c=app.test_client();login(c);sid=ctl.clients[0]['id']
    with connect(app.config['DATABASE']) as db:db.execute('UPDATE sessions SET seen=?',(time.time()-1000,))
    ctl.counters[str(sid)]=dict(up=10,down=20);sample(app,ctl)
    assert len(ctl.clients)==1
    with connect(app.config['DATABASE']) as db:db.execute('UPDATE sessions SET started=?',(time.time()-15000,))
    ctl.counters[str(sid)]=dict(up=20,down=30);sample(app,ctl)
    assert ctl.clients==[]
