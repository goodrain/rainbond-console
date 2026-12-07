"""Fetch only the fixed public source inputs; the preparer authenticates again."""
from pathlib import Path
import hashlib
import json
import sys
import urllib.parse
import urllib.request


def fetch(destination):
    lock = json.loads((Path(__file__).resolve().parent / 'source-lock.json').read_text())
    destination.mkdir(parents=True, exist_ok=False)
    for entry in lock['inputs']:
        name = entry['name']
        url = urllib.parse.urlsplit(entry['url'])
        if Path(name).name != name or url.scheme != 'https' or url.username or url.password:
            raise RuntimeError('Invalid fixed public source input')
        if url.hostname not in {'deb.debian.org', 'download.savannah.nongnu.org'}:
            raise RuntimeError('Unexpected fixed source origin')
        with urllib.request.urlopen(entry['url'], timeout=120) as response:
            data = response.read(entry['size'] + 1)
        if len(data) != entry['size'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise RuntimeError('Fixed public source checksum/size mismatch: ' + name)
        (destination / name).write_bytes(data)


if __name__ == '__main__':
    fetch(Path(sys.argv[1]))
