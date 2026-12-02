"""doc2html / doc2text / doc2docx / prepare / uid2text / pdf2text / html2text /
doc2htmlByBLob / countwords, end to end through Flask."""
import io
import os
import zipfile

import pytest

from .helpers import (make_docx, make_text_pdf, make_image_pdf, convert_with_soffice,
                       requires_binary)

HE = 'שלום עולם, זהו טקסט עברי'
RU = 'Привет мир, это русский текст'
EN = 'Hello archive'


@pytest.fixture
def docx_uid(cdn, mdb, tmp_path):
    uid = 'docxA1'
    cdn.put(uid, make_docx(str(tmp_path / 'a.docx'), [HE, RU, EN]))
    mdb.add_file(uid, 'lesson.docx')
    return uid


def doc2html_dir(base_dir, uid):
    return os.path.join(base_dir, 'doc2html', uid[:2], uid)


# ---------------------------------------------------------------------------
# docx
# ---------------------------------------------------------------------------

def test_doc2text_docx(client, docx_uid, base_dir):
    resp = client.get('/doc2text/%s' % docx_uid)
    assert resp.status_code == 200
    assert resp.get_data(as_text=True) == '\n'.join([HE, RU, EN])
    # downloaded file is kept in the uid directory
    assert os.path.isfile(os.path.join(doc2html_dir(base_dir, docx_uid), '%s.docx' % docx_uid))


def test_doc2docx_returns_the_docx(client, docx_uid):
    resp = client.get('/doc2docx/%s' % docx_uid)
    assert resp.status_code == 200
    body = resp.get_data()
    assert zipfile.is_zipfile(io.BytesIO(body))


@requires_binary('pandoc')
def test_doc2html_docx(client, docx_uid, base_dir):
    resp = client.get('/doc2html/%s' % docx_uid)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for text in (HE, RU, EN):
        assert text in html
    assert '<p>' in html
    # tidy show-body-only: no document wrapper
    assert '<html' not in html.lower()
    assert '<head' not in html.lower()
    assert os.path.isfile(os.path.join(doc2html_dir(base_dir, docx_uid), '%s.html' % docx_uid))


@requires_binary('pandoc')
def test_doc2html_second_call_served_from_cache(client, docx_uid, cdn):
    first = client.get('/doc2html/%s' % docx_uid).get_data()
    os.remove(os.path.join(cdn.root, docx_uid))  # CDN no longer needed
    second = client.get('/doc2html/%s' % docx_uid)
    assert second.status_code == 200
    assert second.get_data() == first


def test_doc2text_rejects_bad_uid(client):
    resp = client.get('/doc2text/abc-def')
    assert resp.status_code == 400


def test_prepare_many(client, docx_uid):
    resp = client.get('/prepare/%s,missingX' % docx_uid)
    assert resp.status_code == 200
    assert resp.get_json() == [
        {'code': 200, 'message': ''},
        {'code': 404, 'message': 'No file type for missingX'},
    ]


def test_uid2text_docx(client, docx_uid):
    resp = client.get('/uid2text/%s' % docx_uid)
    assert resp.status_code == 200
    assert resp.get_data(as_text=True) == '\n'.join([HE, RU, EN])


def test_uid2text_unsupported_type(client, mdb):
    mdb.add_file('mp3X', 'audio.mp3')
    resp = client.get('/uid2text/mp3X')
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# doc (binary, needs LibreOffice)
# ---------------------------------------------------------------------------

@pytest.fixture(scope='session')
def legacy_doc_file(tmp_path_factory):
    import shutil
    if shutil.which('soffice') is None and not os.path.exists('/usr/bin/soffice'):
        pytest.skip('soffice not installed')
    d = tmp_path_factory.mktemp('legacy_doc')
    src = make_docx(str(d / 'legacy.docx'), [HE, RU, EN])
    out = convert_with_soffice(src, str(d / 'out'), 'doc')
    assert os.path.isfile(out)
    return out


def test_doc2text_legacy_doc_converted_by_soffice(client, cdn, mdb, legacy_doc_file, monkeypatch):
    from app.doc2html import conversionFunctions
    # soffice is slow under emulation (amd64 image on an arm Mac)
    monkeypatch.setattr(conversionFunctions, 'SOFFICE_PER_FILE_TIMEOUT', 180)
    uid = 'legacyD1'
    cdn.put(uid, legacy_doc_file)
    mdb.add_file(uid, 'old.doc')
    resp = client.get('/doc2text/%s' % uid)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    text = resp.get_data(as_text=True)
    for line in (HE, RU, EN):
        assert line in text


# ---------------------------------------------------------------------------
# pdf
# ---------------------------------------------------------------------------

@requires_binary('pdftotext')
def test_pdf2text_text_layer(client, cdn, mdb, tmp_path):
    uid = 'pdfT1'
    cdn.put(uid, make_text_pdf(str(tmp_path / 't.pdf'), 'Hello archive PDF test'))
    mdb.add_file(uid, 'book.pdf')
    resp = client.get('/pdf2text/%s' % uid)
    assert resp.status_code == 200
    assert 'Hello archive PDF test' in resp.get_data(as_text=True)


@requires_binary('tesseract')
@requires_binary('pdftoppm')
def test_ocr_pdf(tmp_path):
    from app.doc2html.conversionFunctions import ocr_pdf
    text = ocr_pdf(make_image_pdf(str(tmp_path / 's.pdf'), 'ARCHIVE OCR TEST'))
    assert 'ARCHIVE' in text.upper()
    assert 'TEST' in text.upper()


@requires_binary('pdftotext')
@requires_binary('tesseract')
@requires_binary('pdftoppm')
@pytest.mark.xfail(strict=True, reason="known bug: for a PDF without a text layer pdf_to_text tries "
                                       "codec 'iso-8859-8-i', which Python lacks; LookupError -> 500 "
                                       "before the OCR fallback runs")
def test_pdf2text_falls_back_to_ocr(client, cdn, mdb, tmp_path):
    uid = 'pdfS1'
    cdn.put(uid, make_image_pdf(str(tmp_path / 's.pdf'), 'ARCHIVE OCR TEST'))
    mdb.add_file(uid, 'scan.pdf')
    resp = client.get('/pdf2text/%s' % uid)
    assert resp.status_code == 200
    text = resp.get_data(as_text=True).upper()
    assert 'ARCHIVE' in text
    assert 'TEST' in text


def test_pdf2text_rejects_other_types(client, docx_uid):
    resp = client.get('/pdf2text/%s' % docx_uid)
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# html
# ---------------------------------------------------------------------------

LONG_HTML = ('<html><head><title>t</title><style>p{color:red}</style></head><body>'
             '<h1>%s</h1><p>%s</p><p>%s</p><script>var x = 1;</script>'
             '<p>padding padding padding padding padding padding padding</p>'
             '</body></html>') % (HE, RU, EN)


def test_html2text(client, cdn, mdb):
    uid = 'htmlA1'
    cdn.put_bytes(uid, LONG_HTML.encode('utf-8'))
    mdb.add_file(uid, 'page.html')
    resp = client.get('/html2text/%s' % uid)
    assert resp.status_code == 200
    lines = resp.get_data(as_text=True).split('\n')
    assert lines[:3] == [HE, RU, EN]
    assert 'var x' not in resp.get_data(as_text=True)


def test_uid2text_html_is_cached(client, cdn, mdb, base_dir):
    uid = 'htmlB1'
    cdn.put_bytes(uid, LONG_HTML.encode('utf-8'))
    mdb.add_file(uid, 'page.html')
    first = client.get('/uid2text/%s' % uid)
    assert first.status_code == 200
    assert os.path.isfile(os.path.join(doc2html_dir(base_dir, uid), '%s.txt' % uid))
    os.remove(os.path.join(cdn.root, uid))
    second = client.get('/uid2text/%s' % uid)
    assert second.get_data() == first.get_data()


@pytest.mark.xfail(strict=True, reason='known bug: html_to_text keeps trying encodings for '
                                       'files under 100 chars, utf-8 Hebrew ends up decoded as latin1')
def test_html2text_short_utf8_file(client, cdn, mdb):
    uid = 'htmlS1'
    cdn.put_bytes(uid, ('<p>%s</p>' % HE).encode('utf-8'))
    mdb.add_file(uid, 'short.html')
    resp = client.get('/html2text/%s' % uid)
    assert resp.get_data(as_text=True) == HE


# ---------------------------------------------------------------------------
# preview (upload a docx, get html json)
# ---------------------------------------------------------------------------

@requires_binary('pandoc')
def test_doc2html_by_blob(client, tmp_path):
    path = make_docx(str(tmp_path / 'upload.docx'), [HE, EN])
    with open(path, 'rb') as f:
        data = {'doc': (io.BytesIO(f.read()), 'upload.docx')}
    resp = client.post('/doc2htmlByBLob', data=data, content_type='multipart/form-data')
    assert resp.status_code == 200
    html = resp.get_json()['html']
    assert HE in html
    assert EN in html


def test_doc2html_by_blob_requires_file(client):
    resp = client.post('/doc2htmlByBLob', data={}, content_type='multipart/form-data')
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# countwords
# ---------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason='known bug in fetchfile.fetch_doc: file_is_doc() is used as '
                                       'a context manager and os.path.exists() is compared to None')
def test_countwords(client, docx_uid):
    resp = client.get('/countwords?f=%s' % docx_uid)
    assert resp.status_code == 200
    assert {'Hello': 1, 'archive': 1} in resp.get_json()
