"""Check every host ELF in a trusted, extracted Mash package, including .node and .so."""
import os
import platform
import subprocess
import sys
from pathlib import Path

machine = {"x86_64": 62, "aarch64": 183}[platform.machine()]
root = Path(sys.argv[1])
checked = skipped = failed = 0


def inspect(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True,
                                   env={**os.environ, "LC_ALL": "C"})


for path in root.rglob("*"):
    if path.is_symlink() or not path.is_file():
        continue
    with path.open("rb") as stream:
        header = stream.read(20)
    if not header.startswith(b"\x7fELF"):
        continue
    if len(header) != 20:
        sys.exit(f"Truncated ELF: {path}")
    # Multi-platform npm packages can ship unused foreign or musl variants.
    if int.from_bytes(header[18:20], "little") != machine or "musl" in str(path.relative_to(root)):
        skipped += 1
        continue
    try:
        if "(NEEDED)" not in inspect("readelf", "-d", path):
            continue  # Static executable or object with no dynamic dependencies.
        output = inspect("ldd", path)
        checked += 1
        for line in output.splitlines():
            if "not found" in line:
                print(f"{path}: {line.strip()}", file=sys.stderr)
                failed += 1
    except subprocess.CalledProcessError as error:
        print(f"Cannot inspect {path}: {error.output}", file=sys.stderr)
        failed += 1

print(f"ELF: {checked} dynamically linked, {skipped} foreign/musl, {failed} errors")
sys.exit(bool(failed or not checked))
