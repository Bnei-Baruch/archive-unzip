"""Word sometimes stores pieces of a paragraph inside <w:dir> or <w:bdo>
(text direction wrappers, usually left by pasted right-to-left text).

Pandoc and python-docx skip these elements with everything inside them, so
the text disappears from the html and from the plain text, while Word shows
it as usual. Here the wrappers are taken off and their content stays.
"""
import os
import re
import tempfile
import zipfile
from contextlib import contextmanager

PART = re.compile(r'^word/(document|footnotes|endnotes|comments|header\d*|footer\d*)\.xml$')
WRAPPER_START = re.compile(rb'<w:(?:dir|bdo)(?=[\s/>])')
WRAPPER_TAG = re.compile(rb'</?w:(?:dir|bdo)(?:\s[^>]*)?/?>')

# Word closes every wrapper with a "pop directional formatting" character.
# Without the wrapper it is an invisible leftover, unless the text itself
# holds one of the characters that it closes.
PDF_CHAR = '\u202c'.encode('utf8')
OPENING_CHARS = [c.encode('utf8') for c in '\u202a\u202b\u202d\u202e']


def unwrap(xml):
    if not WRAPPER_START.search(xml):
        return xml
    xml = WRAPPER_TAG.sub(b'', xml)
    if not any(c in xml for c in OPENING_CHARS):
        xml = xml.replace(PDF_CHAR, b'')
    return xml


def has_wrappers(docx_path):
    with zipfile.ZipFile(docx_path) as src:
        return any(WRAPPER_START.search(src.read(name))
                   for name in src.namelist() if PART.match(name))


@contextmanager
def without_wrappers(docx_path):
    """Path of a docx with the same text and no wrappers.

    This is the file itself when it has none. Otherwise it is a temporary
    copy: the original is what people download and never changes.
    """
    if not has_wrappers(docx_path):
        yield docx_path
        return

    with tempfile.TemporaryDirectory() as temp_dir:
        copy_path = os.path.join(temp_dir, os.path.basename(docx_path))
        with zipfile.ZipFile(docx_path) as src, \
                zipfile.ZipFile(copy_path, 'w', zipfile.ZIP_DEFLATED) as dest:
            for item in src.infolist():
                data = src.read(item.filename)
                dest.writestr(item, unwrap(data) if PART.match(item.filename) else data)
        yield copy_path
