#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate only disposable trust and inert channel fixtures, never station bytes."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile


def package(dest, name, version, key=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        root.chmod(0o755)
        (root/'DEBIAN').mkdir()
        (root/'DEBIAN/control').write_text(
            f'Package: {name}\nVersion: {version}\nArchitecture: all\n'
            'Maintainer: Test <test@example.invalid>\nDescription: Disposable repository test only\n')
        if key:
            target = root/'usr/share/keyrings/wsprrypi-archive-keyring.gpg'
            target.parent.mkdir(parents=True)
            target.write_bytes(key.read_bytes())
        path = dest/f'{name}_{version}_all.deb'
        subprocess.run(['dpkg-deb','--build','--root-owner-group',root,path],
                       env=dict(os.environ,SOURCE_DATE_EPOCH='1'),check=True)


if __name__ == '__main__':
    dest, key = map(Path, sys.argv[1:])
    package(dest,'wsprrypi-archive-keyring','1~test1',key)
    for name in ('station-demo','insights-demo'):
        for suffix in ('', '~~dev.1','~alpha.1','~beta.1','~rc.2','~rc.10'):
            package(dest,name,'1.0-1' if not suffix else ('3.0' if suffix.startswith(('~~dev','~alpha')) else '2.0')+suffix+'-1')
