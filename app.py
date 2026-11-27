import os, sqlite3, secrets, hmac, uuid
from datetime import datetime, timezone
from pathlib import Path
from functools import wraps
from flask import Flask, request, jsonify, render_template, abort, send_file
from werkzeug.middleware.proxy_fix import ProxyFix

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'tracker.sqlite3'
PHOTO_DIR = ROOT / 'private_photos'
PHOTO_DIR.mkdir(exist_ok=True)
app = Flask(__name__)
# Enable only when the app is behind exactly one trusted reverse proxy.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
ADMIN_KEY = os.environ.get('TRACKER_ADMIN_KEY', '')
PUBLIC_BASE_URL = os.environ.get('PUBLIC_BASE_URL', '').rstrip('/')


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS links (
            token TEXT PRIMARY KEY, label TEXT NOT NULL, created_at TEXT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL,
            visited_at TEXT NOT NULL, ip TEXT NOT NULL, user_agent TEXT NOT NULL,
            consent_version TEXT NOT NULL, photo_name TEXT)''')


def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        supplied = request.headers.get('X-Admin-Key', '')
        if not ADMIN_KEY or not hmac.compare_digest(supplied, ADMIN_KEY):
            return jsonify(error='Unauthorized'), 401
        return fn(*args, **kwargs)
    return wrapped


@app.get('/health')
def health():
    return jsonify(status='ok')


@app.post('/api/links')
@admin_required
def create_link():
    data = request.get_json(silent=True) or {}
    label = str(data.get('label', 'Visit link'))[:80]
    token = secrets.token_urlsafe(24)
    with db() as c:
        c.execute('INSERT INTO links(token,label,created_at) VALUES(?,?,?)',
                  (token, label, datetime.now(timezone.utc).isoformat()))
    base = PUBLIC_BASE_URL or request.host_url.rstrip('/')
    return jsonify(token=token, url=f'{base}/r/{token}')


@app.get('/r/<token>')
def landing(token):
    with db() as c:
        link = c.execute('SELECT token,label FROM links WHERE token=?', (token,)).fetchone()
    if not link:
        abort(404)
    return render_template('consent.html', token=token, label=link['label'])


@app.post('/r/<token>/continue')
def continue_visit(token):
    with db() as c:
        link = c.execute('SELECT token FROM links WHERE token=?', (token,)).fetchone()
        if not link:
            abort(404)
        if request.form.get('data_consent') != 'yes':
            return render_template('consent.html', token=token, label='Ссылка', error='Нужно отдельно согласиться на запись технических данных.'), 400
        ip = request.remote_addr or 'unknown'
        ua = request.headers.get('User-Agent', '')[:500]
        cur = c.execute('''INSERT INTO visits(token,visited_at,ip,user_agent,consent_version)
            VALUES(?,?,?,?,?)''', (token, datetime.now(timezone.utc).isoformat(), ip, ua, 'v1'))
        visit_id = cur.lastrowid
    return render_template('camera.html', token=token, visit_id=visit_id)


@app.post('/r/<token>/photo/<int:visit_id>')
def upload_photo(token, visit_id):
    if request.form.get('camera_consent') != 'yes' or 'photo' not in request.files:
        return jsonify(error='Camera consent and photo are required'), 400
    photo = request.files['photo']
    if photo.mimetype not in ('image/jpeg', 'image/png', 'image/webp'):
        return jsonify(error='Unsupported image type'), 415
    with db() as c:
        row = c.execute('SELECT id FROM visits WHERE id=? AND token=?', (visit_id, token)).fetchone()
        if not row:
            abort(404)
        name = f'{uuid.uuid4().hex}.jpg'
        # Browser sends a JPEG captured from the consented camera preview.
        photo.save(PHOTO_DIR / name)
        c.execute('UPDATE visits SET photo_name=? WHERE id=?', (name, visit_id))
    return jsonify(status='saved')


@app.get('/api/visits')
@admin_required
def visits():
    with db() as c:
        rows = c.execute('''SELECT v.id,v.token,l.label,v.visited_at,v.ip,v.user_agent,
            v.consent_version,v.photo_name FROM visits v JOIN links l ON l.token=v.token
            ORDER BY v.id DESC LIMIT 300''').fetchall()
    return jsonify(visits=[dict(r) for r in rows])


@app.get('/api/photos/<int:visit_id>')
@admin_required
def get_photo(visit_id):
    with db() as c:
        row = c.execute('SELECT photo_name FROM visits WHERE id=?', (visit_id,)).fetchone()
    if not row or not row['photo_name']:
        abort(404)
    return send_file(PHOTO_DIR / row['photo_name'], mimetype='image/jpeg', as_attachment=True)


init_db()
if __name__ == '__main__':
    # Put behind a real HTTPS reverse proxy before exposing it publicly.
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT', '8080')), debug=False)
