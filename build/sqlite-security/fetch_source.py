"""Fetch an immutable official SQLite canonical source and verify both recorded checksums."""
from pathlib import Path
import hashlib,json,sys,urllib.request,zipfile,io
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
url='https://sqlite.org/2026/sqlite-src-3540100.zip'
sha256='387e7f6cad4797b17848c07d453dc6606917bb356a6cfe5a3abafd38c240c71b'
sha3='877c6f4996ce7adb368686bce21638de9e3d91534832ad3d9d119037d1bc22ad'
data=urllib.request.urlopen(url,timeout=120).read()
if hashlib.sha256(data).hexdigest()!=sha256 or hashlib.sha3_256(data).hexdigest()!=sha3:raise SystemExit('SQLite source checksum mismatch')
with zipfile.ZipFile(io.BytesIO(data)) as archive:
 for info in archive.infolist():
  rel=Path(info.filename)
  if rel.is_absolute() or '..' in rel.parts:raise SystemExit('Invalid source archive path')
 archive.extractall(out)
 for info in archive.infolist():
  p=out/info.filename;mode=(info.external_attr>>16)&0o777
  if p.is_file() and not p.is_symlink() and mode:p.chmod(mode)
r={'upstream':'SQLite','version':'3.54.1','source_url':url,'source_archive_sha256':sha256,'source_archive_sha3_256':sha3,'source_id':'2026-10-16 14:45:20 555e07ef33f69a0957d24d8e555b702464a131d6f1607f4c3c1e4551e8e6ca76','custom_build':'Debian-feature-compatible fixed-source overlay, not a Debian package version claim'}
(out/'source-identity.json').write_text(json.dumps(r,indent=2)+'\n')
