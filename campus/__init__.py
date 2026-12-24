"""Purpose: creates and configures the Flask campus portal app.
This file initializes the web application, sets secure defaults, and registers the student/admin routes used by the portal.
It is responsible for app setup, controller wiring, and global security/error handling.
"""

import os
import secrets
from ipaddress import ip_address
from pathlib import Path
from flask import Flask, render_template
from .db import init_db
from .network import Controller, OfflineController


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(SECRET_KEY=os.environ.get('PORTAL_SECRET'),
                      DATABASE=os.environ.get('PORTAL_DATABASE', str(Path(app.instance_path) / 'portal.sqlite')),
                      CONTROLLER_SOCKET=os.environ.get('CONTROLLER_SOCKET', '/run/campus/controller.sock'),
                      OFFLINE=os.environ.get('PORTAL_OFFLINE') == '1',
                      PORTAL_URL=os.environ.get('PORTAL_URL', 'https://portal.campus.test'),
                      TRUST_LOCAL_PROXY=os.environ.get('TRUST_LOCAL_PROXY') == '1',
                      SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      MAX_CONTENT_LENGTH=32768, IDLE_TIMEOUT=900, ABSOLUTE_TIMEOUT=14400)
    if config:
        app.config.update(config)
    if not app.config['SECRET_KEY']:
        if app.config.get('TESTING') or app.config['OFFLINE']:
            app.config['SECRET_KEY'] = secrets.token_hex(32)
        else:
            raise RuntimeError('Set PORTAL_SECRET using a cryptographically random value')
    init_db(app.config['DATABASE'])
    app.extensions['controller'] = app.config.get('CONTROLLER') or (
        OfflineController() if app.config['OFFLINE'] else Controller(app.config['CONTROLLER_SOCKET']))
    if app.config['TRUST_LOCAL_PROXY']:
        original = app.wsgi_app
        def local_proxy(environ, start_response):
            if environ.get('REMOTE_ADDR') == '127.0.0.1' and environ.get('wsgi.url_scheme') == 'https':
                try:
                    environ['REMOTE_ADDR'] = str(ip_address(environ.get('HTTP_X_REAL_IP', '127.0.0.1')))
                except ValueError:
                    pass
            return original(environ, start_response)
        app.wsgi_app = local_proxy
    from .views import bp
    app.register_blueprint(bp)

    @app.teardown_appcontext
    def close_db(error=None):
        from flask import g
        db = g.pop('db', None)
        if db:
            db.close()

    @app.after_request
    def headers(response):
        response.headers.update({'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'same-origin', 'Cache-Control': 'no-store',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    for code in (400, 403, 404, 409, 413, 429, 500, 503):
        app.register_error_handler(code, lambda e: (render_template('error.html', title=str(e.code), error=e), e.code))
    return app
