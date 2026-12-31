import zipfile

from app.doc2html.bidi_wrappers import has_wrappers, unwrap, without_wrappers

PDF = '\u202c'


def run(text):
    return '<w:r><w:t>%s</w:t></w:r>' % text


def body(content):
    return ('<w:body><w:p>%s</w:p></w:body>' % content).encode('utf8')


def make_docx(path, document):
    with zipfile.ZipFile(str(path), 'w') as z:
        z.writestr('word/document.xml', document)
        z.writestr('word/media/image1.png', b'<w:dir>not xml</w:dir>')
    return str(path)


def test_unwrap_nested_wrappers():
    xml = body('<w:dir w:val="rtl">' + run('a') +
               '<w:dir w:val="ltr">' + run('b') + run(PDF) + '</w:dir>' +
               run(PDF) + '</w:dir>')

    assert unwrap(xml) == body(run('a') + run('b') + run('') + run(''))


def test_unwrap_bdo_and_empty_wrapper():
    xml = body('<w:bdo w:val="rtl">' + run('a') + '</w:bdo><w:dir w:val="rtl"/>')

    assert unwrap(xml) == body(run('a'))


def test_unwrap_keeps_pdf_char_that_closes_a_character_in_the_text():
    text = run('\u202b' + 'a' + PDF)
    xml = body('<w:dir w:val="rtl">' + text + '</w:dir>')

    assert unwrap(xml) == body(text)


def test_unwrap_leaves_other_elements():
    xml = body('<w:pPr><w:bidi/></w:pPr><w:bdr w:val="single"/>'
               '<w:dirty/>' + run('a' + PDF))

    assert unwrap(xml) == xml


def test_file_without_wrappers_is_used_as_is(tmp_path):
    path = make_docx(tmp_path / 'a.docx', body(run('a')))

    assert not has_wrappers(path)
    with without_wrappers(path) as used:
        assert used == path


def test_file_with_wrappers_is_read_from_a_copy(tmp_path):
    path = make_docx(tmp_path / 'a.docx',
                     body('<w:dir w:val="rtl">' + run('a') + '</w:dir>'))
    with open(path, 'rb') as f:
        original = f.read()

    assert has_wrappers(path)
    with without_wrappers(path) as used:
        assert used != path
        with zipfile.ZipFile(used) as z:
            assert z.read('word/document.xml') == body(run('a'))
            assert z.read('word/media/image1.png') == b'<w:dir>not xml</w:dir>'

    with open(path, 'rb') as f:
        assert f.read() == original
