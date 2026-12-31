#!/usr/bin/env python3
"""Create releases/<version>/manifest.json for an image you have built.

Usage:
  python3 agent/make_release.py 1.0.0 --notes "first release"
  python3 agent/make_release.py 1.1.0-deaf --notes "BROKEN: ignores commands"
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest import manifest_path      # noqa: E402
from runtime import image_id            # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument('version')
    p.add_argument('--notes', default='')
    p.add_argument('--requires-firmware', default=None, help="e.g. '>=1.0.0'")
    a = p.parse_args()

    image = f'robot:{a.version}'
    iid = image_id(image)
    if iid is None:
        sys.exit(f'image {image} not found - build it first: ./docker/build.sh {a.version}')

    m = {
        'version': a.version,
        'software': {'image': image, 'image_id': iid},
        'firmware': None,
        'requires': {'firmware': a.requires_firmware} if a.requires_firmware else {},
        'notes': a.notes,
    }
    path = manifest_path(a.version)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(m, f, indent=2)
        f.write('\n')
    print(f'wrote {path}')
    print(f'  image    {image}')
    print(f'  image_id {iid[:19]}...')


if __name__ == '__main__':
    main()
