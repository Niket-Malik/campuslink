PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS roles(name TEXT PRIMARY KEY CHECK(name IN ('admin','student')));
INSERT OR IGNORE INTO roles VALUES('admin'),('student');
CREATE TABLE IF NOT EXISTS plans(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, download INTEGER NOT NULL CHECK(download BETWEEN 128 AND 100000),
 upload INTEGER NOT NULL CHECK(upload BETWEEN 128 AND 100000), quota INTEGER NOT NULL CHECK(quota>0),
 period TEXT NOT NULL CHECK(period IN ('daily','monthly')), policy TEXT NOT NULL CHECK(policy IN ('block','throttle')),
 description TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 throttle_download INTEGER NOT NULL DEFAULT 500 CHECK(throttle_download BETWEEN 128 AND 100000),
 throttle_upload INTEGER NOT NULL DEFAULT 500 CHECK(throttle_upload BETWEEN 128 AND 100000));
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password BLOB NOT NULL,
 role TEXT NOT NULL REFERENCES roles(name), plan_id INTEGER REFERENCES plans(id), enabled INTEGER NOT NULL DEFAULT 1,
 failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
 id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id),
 ip TEXT NOT NULL, mac TEXT, started REAL NOT NULL, seen REAL NOT NULL, ended REAL,
 state TEXT NOT NULL DEFAULT 'active', epoch TEXT NOT NULL DEFAULT '', up_counter INTEGER NOT NULL DEFAULT 0,
 down_counter INTEGER NOT NULL DEFAULT 0, upload INTEGER NOT NULL DEFAULT 0, download INTEGER NOT NULL DEFAULT 0,
 throttled INTEGER NOT NULL DEFAULT 0, sampled_at REAL NOT NULL DEFAULT 0,
 upload_mbps REAL, download_mbps REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_user ON sessions(user_id) WHERE state='active';
CREATE UNIQUE INDEX IF NOT EXISTS one_active_client ON sessions(ip) WHERE state='active' AND mac IS NOT NULL;
CREATE INDEX IF NOT EXISTS sessions_token ON sessions(token,state);
CREATE TABLE IF NOT EXISTS quota_periods(
 user_id INTEGER NOT NULL REFERENCES users(id), period_key TEXT NOT NULL, upload INTEGER NOT NULL DEFAULT 0,
 download INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id,period_key));
CREATE TABLE IF NOT EXISTS usage_records(
 id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id), at REAL NOT NULL,
 upload INTEGER NOT NULL, download INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS usage_time ON usage_records(at);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts(ip TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempt_time ON login_attempts(ip,at);
CREATE TABLE IF NOT EXISTS configuration(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
