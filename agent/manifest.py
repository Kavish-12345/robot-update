"""manifest: read and verify release manifests.

A manifest describes one release:  releases/<version>/manifest.json

{
  "version": "1.1.0",
  "software": {"image": "robot:1.1.0", "image_id": "sha256:..."},
  "firmware": null,                      <- ESP32 firmware, added in week 3
  "requires": {"firmware": ">=1.0.0"},   <- optional compatibility rule
  "notes": "what changed"
}
"""

import json
import os

from runtime import REPO, image_id

RELEASES_DIR = os.path.join(REPO, 'releases')


class ManifestError(Exception):
    """The release must not be installed (missing, invalid, tampered, incompatible)."""


def manifest_path(version):
    return os.path.join(RELEASES_DIR, version, 'manifest.json')


def load(version):
    path = manifest_path(version)
    if not os.path.exists(path):
        raise ManifestError(f'no manifest for {version} ({path})')
    with open(path) as f:
        try:
            m = json.load(f)
        except json.JSONDecodeError as e:
            raise ManifestError(f'manifest for {version} is not valid JSON: {e}')
    for key in ('version', 'software'):
        if key not in m:
            raise ManifestError(f'manifest for {version} has no "{key}"')
    if m['version'] != version:
        raise ManifestError(f'manifest says version {m["version"]}, expected {version}')
    for key in ('image', 'image_id'):
        if key not in m['software']:
            raise ManifestError(f'manifest for {version} has no software.{key}')
    return m


def parse_version(v):
    """'1.2.3' or '1.2.3-deaf' -> (1, 2, 3). The suffix is ignored for comparisons."""
    core = v.split('-', 1)[0]
    return tuple(int(x) for x in core.split('.'))


def satisfies(actual, rule):
    """Does version `actual` satisfy a rule like '>=1.0.0'?"""
    for op in ('>=', '<=', '==', '>', '<'):
        if rule.startswith(op):
            a, b = parse_version(actual), parse_version(rule[len(op):])
            return {'>=': a >= b, '<=': a <= b, '==': a == b,
                    '>': a > b, '<': a < b}[op]
    raise ManifestError(f'bad version rule: {rule}')


def verify(m, firmware_version=None):
    """Raise ManifestError unless this release is safe to install.

    Checks: the image exists locally, its fingerprint matches the manifest,
    and the compatibility rules fit the rest of the robot.
    """
    image = m['software']['image']
    actual = image_id(image)
    if actual is None:
        raise ManifestError(f'image {image} not found on this robot')
    if actual != m['software']['image_id']:
        raise ManifestError(f'image {image} fingerprint mismatch: '
                            f'expected {m["software"]["image_id"][:19]}..., '
                            f'found {actual[:19]}...')
    rule = m.get('requires', {}).get('firmware')
    if rule and firmware_version is not None and not satisfies(firmware_version, rule):
        raise ManifestError(f'needs firmware {rule}, robot has {firmware_version}')
