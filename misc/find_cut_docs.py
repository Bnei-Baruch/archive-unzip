#!/usr/bin/env python3
"""Find cached docx files whose html/txt were converted with text missing.

Prints the uid of every BASE_DIR/doc2html/*/*/*.docx that holds text
direction wrappers (see app/doc2html/bidi_wrappers.py). With --clear it also
removes the saved html and txt of these files, so they are converted again on
the next request. The docx files are never removed.
"""
import argparse
import glob
import os
import sys

# Imported from the file's own directory: the app package requires flask.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, 'app', 'doc2html'))
from bidi_wrappers import has_wrappers  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--base-dir', default=os.environ.get('BASE_DIR', 'assets'))
    parser.add_argument('--clear', action='store_true',
                        help='remove the saved html and txt of the files found')
    args = parser.parse_args()

    root = os.path.join(args.base_dir, 'doc2html')
    if not os.path.isdir(root):
        sys.exit('No such directory: %s' % root)

    pattern = os.path.join(glob.escape(root), '*', '*', '*.docx')
    for path in sorted(glob.glob(pattern)):
        try:
            found = has_wrappers(path)
        except Exception as e:
            print('Failed to read %s: %s' % (path, e), file=sys.stderr)
            continue
        if not found:
            continue

        stem = path[:-len('.docx')]
        print(os.path.basename(stem))
        if args.clear:
            for saved in (stem + '.html', stem + '.txt'):
                if os.path.exists(saved):
                    os.remove(saved)


if __name__ == '__main__':
    main()
