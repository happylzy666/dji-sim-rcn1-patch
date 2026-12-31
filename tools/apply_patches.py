#!/usr/bin/env python3
"""Apply the RCN1 real-scene patches to a DJI Simulator 1.4.0 32-bit modded APK.

The script verifies the base APK and libil2cpp.so hashes, applies three
fixed-offset patches, updates the ZIP CRC, and optionally signs with apksigner.

Usage:
    python3 tools/apply_patches.py \
        --base /path/to/第三方修改版.apk \
        --out patched.apk \
        --key testkey.pk8 \
        --cert testkey.x509.pem
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

BASE_APK_SHA256 = "9584c7f26cf9b2e8b428b7aaede9e4f22a30f88a580ac6a8cf3453027376dfe8"
BASE_LIB_SHA256 = "834a131b5c93dacf84244eb2d0b74d4a402d51491b8f998c1292f25eb9be5112"
LIB_ENTRY = "lib/armeabi-v7a/libil2cpp.so"

# (offset, expected original bytes, replacement bytes, description)
PATCHES = [
    (0x15A2958, bytes.fromhex("5100000a"), bytes.fromhex("f3ac130a"),
     "BindRC: loop-exhausted branch -> code cave"),
    (0x1A8DD2C,
     bytes(16),
     bytes.fromhex("100095e5970050e30f53ec0a5953ecea"),
     "BindRC: code cave (RC151 bypass)"),
    (0x15F8B14, bytes.fromhex("000097e5"), bytes.fromhex("d8ffffea"),
     "GetSupportedDrones: RC151 -> RC331 supported list"),
    (0x17A8CB4, bytes.fromhex("70402de9"), bytes.fromhex("1eff2fe1"),
     "UpgradeManager.AutoCheckUpgrade: return immediately"),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def apply_lib_patches(lib: bytes) -> bytes:
    data = bytearray(lib)
    for offset, old, new, label in PATCHES:
        current = bytes(data[offset:offset + len(old)])
        if current != old:
            raise SystemExit(
                f"patch target mismatch at 0x{offset:X} ({label}): "
                f"expected {old.hex()}, found {current.hex()}"
            )
        data[offset:offset + len(new)] = new
    return bytes(data)


def patch_apk(base: str, out: str, allow_unknown_base: bool) -> bytes:
    if os.path.abspath(base) == os.path.abspath(out):
        raise SystemExit("--base and --out must be different files")
    if not allow_unknown_base:
        actual = sha256_file(base)
        if actual != BASE_APK_SHA256:
            raise SystemExit(
                "base APK SHA-256 mismatch:\n"
                f"  expected {BASE_APK_SHA256}\n"
                f"  actual   {actual}\n"
                "Use the exact 1.4.0 32-bit modded base, or pass "
                "--allow-unknown-base at your own risk."
            )

    with zipfile.ZipFile(base) as z:
        info = z.getinfo(LIB_ENTRY)
        if info.compress_type != zipfile.ZIP_STORED:
            raise SystemExit("libil2cpp.so is compressed; this script expects a stored entry")
        lib = z.read(LIB_ENTRY)
        actual_lib = sha256_bytes(lib)
        if actual_lib != BASE_LIB_SHA256:
            raise SystemExit(
                "libil2cpp.so SHA-256 mismatch:\n"
                f"  expected {BASE_LIB_SHA256}\n"
                f"  actual   {actual_lib}"
            )
        patched_lib = apply_lib_patches(lib)

    shutil.copyfile(base, out)
    with open(out, "r+b") as f:
        f.seek(info.header_offset)
        header = f.read(30)
        name_len, extra_len = struct.unpack_from("<HH", header, 26)
        data_offset = info.header_offset + 30 + name_len + extra_len
        f.seek(data_offset)
        f.write(patched_lib)

        crc = zlib.crc32(patched_lib) & 0xFFFFFFFF
        f.seek(info.header_offset + 14)
        f.write(struct.pack("<I", crc))

        size = os.path.getsize(out)
        f.seek(max(0, size - 131072))
        tail = f.read()
        eocd_pos = tail.rfind(b"PK\x05\x06")
        if eocd_pos < 0:
            raise SystemExit("EOCD not found")
        eocd_offset = size - len(tail) + eocd_pos
        f.seek(eocd_offset)
        eocd = f.read(22)
        _, _, _, _, _, cd_size, cd_offset, _ = struct.unpack("<IHHHHIIH", eocd)
        f.seek(cd_offset)
        cd = f.read(cd_size)
        p = 0
        found = False
        while p + 46 <= len(cd):
            if cd[p:p + 4] != b"PK\x01\x02":
                raise SystemExit("bad central directory entry")
            fn_len, ex_len, cm_len = struct.unpack_from("<HHH", cd, p + 28)
            name = cd[p + 46:p + 46 + fn_len].decode("utf-8", "replace")
            if name == LIB_ENTRY:
                f.seek(cd_offset + p + 16)
                f.write(struct.pack("<I", crc))
                found = True
                break
            p += 46 + fn_len + ex_len + cm_len
        if not found:
            raise SystemExit("lib entry not found in central directory")
    return patched_lib


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="1.4.0 32-bit modded APK")
    parser.add_argument("--out", required=True, help="output APK")
    parser.add_argument("--key", help="PKCS#8 private key for apksigner")
    parser.add_argument("--cert", help="X.509 certificate for apksigner")
    parser.add_argument("--allow-unknown-base", action="store_true",
                        help="skip the base APK SHA-256 check (patch bytes are still verified)")
    args = parser.parse_args()

    if bool(args.key) != bool(args.cert):
        raise SystemExit("--key and --cert must be provided together")

    out = os.path.abspath(args.out)
    tmpdir = tempfile.mkdtemp(prefix="rcn1-patch-")
    unsigned = os.path.join(tmpdir, "unsigned.apk")
    try:
        patched_lib = patch_apk(os.path.abspath(args.base), unsigned, args.allow_unknown_base)
        print(f"patched libil2cpp.so: {sha256_bytes(patched_lib)}")

        if args.key:
            apksigner = shutil.which("apksigner")
            if not apksigner:
                raise SystemExit("apksigner not found in PATH; install Android build-tools or omit --key/--cert")
            subprocess.run(
                [apksigner, "sign", "--key", os.path.abspath(args.key),
                 "--cert", os.path.abspath(args.cert), "--out", out, unsigned],
                check=True,
            )
            print("signed with apksigner")
        else:
            shutil.copyfile(unsigned, out)
            print("WARNING: output is unsigned; install after signing")
        print(f"output: {out}")
        print(f"sha256: {sha256_file(out)}")
        print(f"size:   {os.path.getsize(out)} bytes")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
