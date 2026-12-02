#!/bin/sh
# Run the test suite inside the production image, with all real binaries
# (pandoc, soffice, ffmpeg, pdftotext, tesseract, uwsgi).
#
#   misc/run-tests.sh                 # all tests
#   misc/run-tests.sh -k thumbnail    # extra args go to pytest
#
# PLATFORM defaults to linux/amd64, the platform CI builds for production.
set -e
cd "$(dirname "$0")/.."
PLATFORM="${PLATFORM:-linux/amd64}"
IMAGE="${IMAGE:-assets_api:test}"

docker build --platform "$PLATFORM" -t "$IMAGE" .
docker run --rm --platform "$PLATFORM" -e FLASK_ENV=test \
    -v "$PWD/tests:/app/tests:ro" -v "$PWD/requirements-dev.txt:/app/requirements-dev.txt:ro" \
    "$IMAGE" sh -c 'pip install -q --disable-pip-version-check -r requirements-dev.txt && python -m pytest -p no:cacheprovider "$@"' pytest "$@"
