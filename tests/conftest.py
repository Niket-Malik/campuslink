"""Purpose: supplies the shared pytest fixtures for the campus portal test suite.
This file creates the Flask app and fake controller used by portal and accounting tests.
It is responsible for seeding app data and providing request helpers for tests.
"""

import sys
from contextlib import closing
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import bcrypt
from campus import create_app
from campus.db import connect


class RecordingController:
    """Test double ONLY. Production always uses the Linux controller or refuses access."""
    def __init__(self):
        self.counters={}; self.clients=[]; self.epoch='test-epoch'; self.fail=False

    def call(self,op,**data):
        from campus.network import NetworkError
        if self.fail:
            raise NetworkError('Test outage')
        if op=='snapshot':
            return dict(ok=True,epoch=self.epoch,counters=self.counters.copy())
        if op=='binding':
            return dict(ok=True,mac='02:ca:00:00:00:01')
        if op=='reconcile':
            self.clients=data['clients']; return dict(ok=True)
        raise AssertionError(op)


@pytest.fixture
def system(tmp_path):
    controller=RecordingController()
    app=create_app(dict(TESTING=True,DATABASE=str(tmp_path/'test.sqlite'),SECRET_KEY='test-key-only',CONTROLLER=controller))
    with closing(connect(app.config['DATABASE'])) as db, db:
        db.execute("INSERT INTO plans(id,name,download,upload,quota,period,policy) VALUES(1,'Essential',5000,2000,20000000,'daily','block')")
        pw=bcrypt.hashpw(b'correct-password',bcrypt.gensalt(rounds=4))
        db.execute("INSERT INTO users(id,username,name,password,role,plan_id) VALUES(1,'student-a','Student A',?,'student',1),(2,'admin','Administrator',?,'admin',NULL),(3,'student-b','Student B',?,'student',1)",(pw,pw,pw))
    return app,controller


def login(client,role='student',username='student-a',password='correct-password',ip='10.20.30.100'):
    client.get(f'/{role}/login',base_url='https://portal.campus.test',environ_overrides={'REMOTE_ADDR':ip})
    with client.session_transaction(base_url='https://portal.campus.test') as s:
        csrf=s['csrf']
    return client.post(f'/{role}/login',data=dict(csrf=csrf,username=username,password=password),base_url='https://portal.campus.test',environ_overrides={'REMOTE_ADDR':ip})


def post(client,path,data=None,ip='10.20.30.100'):
    with client.session_transaction(base_url='https://portal.campus.test') as s:
        csrf=s['csrf']
    return client.post(path,data=dict(csrf=csrf,**(data or {})),base_url='https://portal.campus.test',environ_overrides={'REMOTE_ADDR':ip})


def get(client,path,ip='10.20.30.100'):
    return client.get(path,base_url='https://portal.campus.test',environ_overrides={'REMOTE_ADDR':ip})
