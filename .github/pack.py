import pathlib
import re
import subprocess
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as apk, zipfile.ZipFile("raw.apk", "w") as result:
    for name in sorted(apk.namelist()):
        if name.endswith("/") or re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC|MF)", name):
            continue
        if name.startswith("lib/") and not name.startswith("lib/arm64-v8a/"):
            continue
        data = apk.read(name)
        if name.startswith("lib/"):
            assert data[:5] == b"\x7fELF\x02" and data[18:20] == b"\xb7\x00"
            path = pathlib.Path("check.so")
            path.write_bytes(data)
            subprocess.run(["llvm-strip", "--strip-unneeded", path], check=True)
            data = path.read_bytes()
            sections = subprocess.check_output(["llvm-readelf", "-S", path])
            assert b".debug_info" not in sections and b".symtab " not in sections
        stored = name.endswith((".so", ".arsc", ".png", ".jpg", ".webp"))
        result.writestr(name, data, zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED, compresslevel=9)
