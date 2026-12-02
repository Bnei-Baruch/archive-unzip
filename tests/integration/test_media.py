"""unzip / thumbnail / km_audio / time_code, end to end through Flask."""
import datetime
import io
import json
import os
import zipfile

import pytest

from .helpers import make_docx, run_ffmpeg, requires_binary


# ---------------------------------------------------------------------------
# unzip (Pillow image comparison)
# ---------------------------------------------------------------------------

def _png(rect):
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (200, 200), 'white')
    ImageDraw.Draw(img).rectangle(rect, fill='black')
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return buf.getvalue()


@pytest.fixture
def zip_uid(cdn):
    uid = 'zipA1'
    left, right = (20, 20, 80, 180), (120, 20, 180, 180)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('page_001.png', _png(left))
        z.writestr('page_002.png', _png(left))   # same page as 001 -> 001 is not unique
        z.writestr('page_003.png', _png(right))
        z.writestr('__MACOSX/junk', b'x')
    cdn.put_bytes(uid, buf.getvalue())
    return uid


def test_unzip_index(client, zip_uid, base_dir):
    resp = client.get('/unzip/%s' % zip_uid)
    assert resp.status_code == 200
    index = json.loads(resp.get_data(as_text=True))
    assert [i['path'] for i in index] == [
        '/assets/unzip/%s/page_00%d.png' % (zip_uid, n) for n in (1, 2, 3)]
    assert all(i['size'] > 0 for i in index)
    assert os.path.isfile(os.path.join(base_dir, 'unzip', zip_uid, 'page_001.png'))


def test_unzip_uids_marks_unique_pages(client, zip_uid):
    resp = client.get('/unzip_uids?uid=%s&uid=missingZ' % zip_uid)
    assert resp.status_code == 200
    body = resp.get_json()
    assert len(body) == 1  # missing uid skipped
    assert body[0]['uid'] == zip_uid
    assert len(body[0]['full']) == 3
    assert [i['path'] for i in body[0]['uniq']] == [
        '/assets/unzip/%s/page_002.png' % zip_uid,
        '/assets/unzip/%s/page_003.png' % zip_uid,
    ]


def test_unzip_missing_uid_is_json_500(client):
    resp = client.get('/unzip/missingZ')
    assert resp.status_code == 500
    assert 'error' in resp.get_json()


# ---------------------------------------------------------------------------
# thumbnail (ffmpeg reading from the CDN over HTTP)
# ---------------------------------------------------------------------------

@pytest.fixture(scope='session')
def sample_mp4(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('video') / 'sample.mp4')
    run_ffmpeg('-f', 'lavfi', '-i', 'testsrc=duration=12:size=320x240:rate=10',
               '-c:v', 'mpeg4', '-movflags', '+faststart', path)
    return path


def test_thumbnail(client, cdn, mdb, sample_mp4, base_dir):
    cdn.put('vidA1.mp4', sample_mp4)
    mdb.on('video_size', lambda sql, params: [{'uid': 'vidA1', 'duration': 8}]
           if params == ('unitA1',) else [])
    resp = client.get('/thumbnail/unitA1')
    assert resp.status_code == 200
    assert resp.get_data()[:3] == b'\xff\xd8\xff'  # JPEG
    assert os.path.isfile(os.path.join(base_dir, 'thumbnail', 'unitA1', 'thumb_orig.jpg'))


def test_thumbnail_no_video(client, mdb):
    mdb.on('video_size', lambda sql, params: [])
    resp = client.get('/thumbnail/unitNone')
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# km_audio (urlretrieve + ffmpeg concat)
# ---------------------------------------------------------------------------

@pytest.fixture(scope='session')
def sample_mp3(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('audio') / 'tone.mp3')
    run_ffmpeg('-f', 'lavfi', '-i', 'sine=frequency=440:duration=1',
               '-c:a', 'libmp3lame', '-b:a', '64k', path)
    return path


def test_km_audio_build_and_file(client, cdn, mdb, sample_mp3, base_dir):
    cdn.put('aud1.mp3', sample_mp3)
    cdn.put('aud2.mp3', sample_mp3)
    mdb.on('km_cu.type_id = 31', lambda sql, params: [
        {'film_date': '2024-01-01', 'km_id': 11, 'km_d': '1'},
        {'film_date': '2024-01-05', 'km_id': 12, 'km_d': '1'},
    ])
    mdb.on("f.type = 'audio'", lambda sql, params: [{'uid': 'aud1'}, {'uid': 'aud2'}])
    mdb.on('DESC', lambda sql, params: [{'date': datetime.date(2000, 1, 1)}])

    resp = client.get('/km_audio/build/likutA1?language=he')
    assert resp.status_code == 200
    assert resp.get_data(as_text=True) == 'ok'
    out = os.path.join(base_dir, 'kitei_makor', 'likutA1_he.mp3')
    assert os.path.getsize(out) > os.path.getsize(sample_mp3)  # two files merged

    resp = client.get('/km_audio/file/likutA1?language=he')
    assert resp.status_code == 200
    with open(out, 'rb') as f:
        assert resp.get_data() == f.read()


# ---------------------------------------------------------------------------
# time_code (webvtt + docx + difflib)
# ---------------------------------------------------------------------------

VTT = """WEBVTT

00:00:00.000 --> 00:00:02.000
hello world this

00:00:02.000 --> 00:00:04.000
is a test of

00:00:04.000 --> 00:00:06.000
timecode mapping
"""


def test_time_code(client, cdn, mdb, tmp_path):
    cdn.put_bytes('vttA1', VTT.encode('utf-8'))
    cdn.put('trA1', make_docx(str(tmp_path / 'tr.docx'),
                              ['hello world this is the', 'test of timecode mapping']))
    mdb.add_file('trA1', 'transcript.docx')
    mdb.on("'insert_type' = 'subtitles'", lambda sql, params: [{'uid': 'vttA1'}])
    mdb.on('SELECT f.* FROM files f', lambda sql, params: [
        {'uid': 'trA1', 'type': 'text', 'properties': {}},
        {'uid': 'vidX', 'type': 'video', 'properties': {'duration': 6}},
    ])

    resp = client.get('/time_code?uid=unitT1&language=he')
    assert resp.status_code == 200
    body = resp.get_json()
    assert body == EXPECTED_TIME_CODE


# Recorded from the pre-upgrade stack (Python 3.6, Flask 1.1, webvtt-py 0.4.6).
EXPECTED_TIME_CODE = {
    '0': {'index': 0, 'timeCode': 0.0},
    '1': {'index': 1, 'timeCode': 0.6},
    '2': {'index': 2, 'timeCode': 1.2},
    '3': {'index': 3, 'timeCode': 1.9},
    '4': {'index': 4, 'timeCode': 2.5},
    '5': {'index': 5, 'timeCode': 2.5},
    '6': {'index': 6, 'timeCode': 3.4},
    '7': {'index': 7, 'timeCode': 4.2},
    '8': {'index': 8, 'timeCode': 5.1},
}


def test_time_code_without_subtitles(client, mdb):
    mdb.on("'insert_type' = 'subtitles'", lambda sql, params: [])
    resp = client.get('/time_code?uid=unitT2&language=he')
    assert resp.status_code == 200
    assert resp.get_json() == {}
