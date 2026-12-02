"""
Shared test setup.

Unit tests (tests/test_*.py) can run on a bare machine: any heavy dependency
that is not installed is replaced by a MagicMock so the pure functions under
test still import.

Integration tests (tests/integration/) need the real libraries and binaries
(Flask, python-docx, pandoc, soffice, ffmpeg, tesseract...). They are meant to
run inside the Docker image (see misc/run-tests.sh) and are skipped when any
of the real libraries is missing.
"""
import importlib
import os
import sys
from unittest.mock import MagicMock

_OPTIONAL_MODULES = ['flask', 'flask.helpers', 'flask_cors', 'pypandoc', 'tidylib', 'docx']

MOCKED_MODULES = []

for _mod in _OPTIONAL_MODULES:
    try:
        importlib.import_module(_mod)
    except ImportError:
        sys.modules[_mod] = MagicMock()
        MOCKED_MODULES.append(_mod)

if 'docx' in MOCKED_MODULES:
    # Make `from docx import Document` work
    sys.modules['docx'].Document = MagicMock()


def pytest_collection_modifyitems(config, items):
    if not MOCKED_MODULES:
        return
    import pytest
    skip = pytest.mark.skip(
        reason='integration tests need real libraries, missing: %s '
               '(run them in Docker: misc/run-tests.sh)' % ', '.join(MOCKED_MODULES))
    integration_dir = os.path.join(os.path.dirname(__file__), 'integration') + os.sep
    for item in items:
        if str(item.fspath).startswith(integration_dir):
            item.add_marker(skip)
