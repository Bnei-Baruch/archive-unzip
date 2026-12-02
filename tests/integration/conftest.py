"""
Fixtures for integration tests.

The app runs for real (Flask, python-docx, pandoc, tidy, soffice, ffmpeg,
pdftotext, tesseract, Pillow...). Only two things are faked:

* MDB: replaced by FakeMDB, which answers the app's SQL from Python data.
* CDN: a local HTTP server serving files from a temp directory; LINKER_URL
  points to it, so every download path in the app (urlretrieve, urlopen,
  ffmpeg reading a URL) goes over real HTTP.

Code here must stay Python 3.6 compatible: the same tests run before and after
dependency upgrades.
"""
import http.server
import os
import re
import shutil
import socketserver
import threading
from contextlib import contextmanager

import pytest


# ---------------------------------------------------------------------------
# Fake MDB
# ---------------------------------------------------------------------------

class FakeCursor(object):
    def __init__(self, mdb):
        self._mdb = mdb
        self._rows = []

    def execute(self, sql, params=None):
        self._mdb.queries.append((sql, params))
        for keyword, handler in self._mdb.handlers:
            if keyword in sql:
                self._rows = list(handler(sql, params))
                return
        raise AssertionError('FakeMDB: unexpected query:\n%s' % sql)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass


class FakeMDB(object):
    """Stand-in for app.mdb.MDB. Register answers with on(keyword, handler)."""

    def __init__(self):
        self.files = {}
        self.queries = []
        self.handlers = []
        # doc2html.get_file_types: "... from files where uid in ('a','b')"
        self.on('from files where uid in', self._files_by_uids)
        # fetchfile.file_is_doc: "... from files where uid = (abc)"
        self.on('from files where uid =', self._files_by_uids)

    def add_file(self, uid, name, type_='text', **extra):
        row = {'uid': uid, 'name': name, 'type': type_}
        row.update(extra)
        self.files[uid] = row
        return row

    def on(self, keyword, handler):
        # newest registration wins
        self.handlers.insert(0, (keyword, handler))

    def _files_by_uids(self, sql, params):
        uids = re.findall(r"[A-Za-z0-9]+", sql.split('where uid', 1)[1])
        return [self.files[u] for u in uids if u in self.files]

    @contextmanager
    def get_cursor(self):
        yield FakeCursor(self)


# ---------------------------------------------------------------------------
# Fake CDN
# ---------------------------------------------------------------------------

class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def _make_handler(root):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.split('?', 1)[0].lstrip('/')
            path = os.path.join(root, name)
            if not name or not os.path.isfile(path):
                self.send_error(404)
                return
            with open(path, 'rb') as f:
                data = f.read()
            self.send_response(200)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


class FakeCDN(object):
    def __init__(self, root, url):
        self.root = root
        self.url = url

    def put(self, name, src_path):
        """Serve src_path at <url>/<name>."""
        shutil.copyfile(src_path, os.path.join(self.root, name))

    def put_bytes(self, name, data):
        with open(os.path.join(self.root, name), 'wb') as f:
            f.write(data)


@pytest.fixture(scope='session')
def cdn(tmp_path_factory):
    root = str(tmp_path_factory.mktemp('cdn'))
    server = _ThreadingHTTPServer(('127.0.0.1', 0), _make_handler(root))
    thread = threading.Thread(target=server.serve_forever)
    thread.daemon = True
    thread.start()
    yield FakeCDN(root, 'http://127.0.0.1:%d/' % server.server_address[1])
    server.shutdown()
    server.server_close()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

@pytest.fixture
def mdb():
    return FakeMDB()


@pytest.fixture
def base_dir(tmp_path):
    d = tmp_path / 'assets'
    d.mkdir()
    return str(d)


def _make_app(env, base_dir, cdn, mdb):
    from app.app import create_app

    app = create_app(env)
    app.config.update(
        BASE_DIR=base_dir,
        LINKER_URL=cdn.url,
        PUBLIC_PATH='/assets',
        FFMPEG_BIN=shutil.which('ffmpeg') or '/usr/local/bin/ffmpeg',
        SOFFICE_BIN=shutil.which('soffice') or '/usr/bin/soffice',
    )
    # extensions copy config values at init time
    app.sendfile._base_dir = base_dir
    app.sendfile._public_path = '/assets'
    app.fetchfile._base_dir = base_dir
    app.fetchfile._linker_url = cdn.url
    app.mdb = mdb
    return app


@pytest.fixture
def app(base_dir, cdn, mdb):
    return _make_app('test', base_dir, cdn, mdb)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def prod_client(base_dir, cdn, mdb):
    return _make_app('production', base_dir, cdn, mdb).test_client()
