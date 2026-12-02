"""App wiring: health, error handler, X-Sendfile in production, CORS, uWSGI."""
import os
import shutil
import socket
import subprocess
import time
import urllib.request

import pytest

from .helpers import make_docx

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_health_check(client):
    resp = client.get('/health_check')
    assert resp.status_code == 200
    assert resp.get_json() == {'status': 'ok'}


def test_errors_are_json_500(client, mdb):
    def boom(sql, params):
        raise RuntimeError('db is down')
    mdb.on('from files where uid in', boom)
    resp = client.get('/doc2text/abc123')
    assert resp.status_code == 500
    assert resp.get_json() == {'error': 'db is down'}


def test_cors_enabled_outside_production(client):
    resp = client.get('/health_check', headers={'Origin': 'http://example.com'})
    assert resp.headers.get('Access-Control-Allow-Origin') in ('*', 'http://example.com')


def test_production_uses_x_accel_redirect(prod_client, cdn, mdb, base_dir, tmp_path):
    uid = 'docxP1'
    cdn.put(uid, make_docx(str(tmp_path / 'p.docx'), ['text']))
    mdb.add_file(uid, 'p.docx')
    resp = prod_client.get('/doc2docx/%s' % uid)
    assert resp.status_code == 200
    expected = os.path.join(base_dir, 'doc2html', uid[:2], uid, '%s.docx' % uid)
    assert os.path.realpath(resp.headers['X-Sendfile']) == os.path.realpath(expected)
    assert resp.headers['X-Accel-Redirect'] == resp.headers['X-Sendfile']
    assert resp.get_data() == b''
    # no CORS in production, nginx adds it
    assert 'Access-Control-Allow-Origin' not in prod_client.get(
        '/health_check', headers={'Origin': 'http://example.com'}).headers


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.mark.skipif(shutil.which('uwsgi') is None, reason='uwsgi not installed')
def test_uwsgi_serves_the_app():
    """Same uwsgi options as the Dockerfile, plus an HTTP router for the test."""
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith('UWSGI_')}
    env['FLASK_ENV'] = 'production'
    proc = subprocess.Popen(
        ['uwsgi', '--http', '127.0.0.1:%d' % port, '--wsgi-file', 'wsgi.py',
         '--callable', 'app', '--master', '--processes', '2', '--threads', '4',
         '--wsgi-env-behavior', 'holy', '--http-auto-chunked', '--http-keepalive',
         '--reload-on-rss', '1024', '--die-on-term'],
        cwd=REPO_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        body = None
        deadline = time.time() + 60
        while time.time() < deadline and proc.poll() is None:
            try:
                body = urllib.request.urlopen('http://127.0.0.1:%d/health_check' % port,
                                              timeout=5).read()
                break
            except Exception:
                time.sleep(0.5)
        if body is None:
            proc.terminate()
            out = proc.communicate(timeout=10)[0].decode('utf-8', 'replace')
            pytest.fail('uwsgi did not answer:\n%s' % out[-4000:])
        assert b'"status"' in body and b'"ok"' in body
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=30)

