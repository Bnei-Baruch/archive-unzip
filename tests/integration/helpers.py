"""Builders for sample files used by integration tests (Python 3.6 compatible)."""
import os
import shutil
import subprocess

import pytest


# ---------------------------------------------------------------------------
# Media builders
# ---------------------------------------------------------------------------

def requires_binary(name):
    return pytest.mark.skipif(shutil.which(name) is None, reason='%s not installed' % name)


def make_docx(path, paragraphs):
    import docx
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    document.save(path)
    return path


def make_text_pdf(path, text, font_size=24):
    """Smallest valid one-page PDF with a line of Helvetica text (ASCII only)."""
    content = ('BT /F1 %d Tf 40 700 Td (%s) Tj ET' % (font_size, text)).encode('ascii')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
        b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n' % len(content) + content + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = bytearray(b'%PDF-1.4\n')
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % i + obj + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    for off in offsets:
        out += b'%010d 00000 n \n' % off
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref)
    with open(path, 'wb') as f:
        f.write(bytes(out))
    return path


def make_image_pdf(path, text):
    """A scanned-looking PDF: the text is pixels only, no text layer.

    Rendered with pdftoppm (poppler) so it does not depend on Pillow being
    built with freetype (the old Python 3.6 image was not).
    """
    from PIL import Image
    pdftoppm = shutil.which('pdftoppm')
    if pdftoppm is None:
        pytest.skip('pdftoppm not installed')
    src = make_text_pdf(path + '.src.pdf', text, font_size=48)
    subprocess.check_call([pdftoppm, '-r', '200', '-png', '-singlefile', src, path + '.page'])
    Image.open(path + '.page.png').convert('RGB').save(path, 'PDF', resolution=200.0)
    return path


def run_ffmpeg(*args):
    ffmpeg = shutil.which('ffmpeg') or '/usr/local/bin/ffmpeg'
    subprocess.check_call([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y'] + list(args))


def convert_with_soffice(src, out_dir, fmt):
    soffice = shutil.which('soffice') or '/usr/bin/soffice'
    subprocess.check_call([soffice, '--headless', '--convert-to', fmt, '--outdir', out_dir, src],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    base = os.path.splitext(os.path.basename(src))[0]
    return os.path.join(out_dir, '%s.%s' % (base, fmt))
