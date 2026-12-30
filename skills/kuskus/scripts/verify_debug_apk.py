"""Inspect an APK with a reviewed external SDK aapt2. No extraction or device operations."""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import zipfile
from pathlib import Path

# Bounds for this small-app recipe, not general Android APK size limits.
MAX_APK = 256 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_MANIFEST = 8 * 1024 * 1024


class Invalid(ValueError):
    pass


class Blocked(ValueError):
    pass


def approved_parser(path, root):
    # No PATH search, no repository tool selection. The operator must review
    # this exact SDK installation before supplying its absolute path.
    if not path or not path.is_absolute():
        raise Blocked("supply the absolute path to a reviewed Android SDK build-tools aapt2")
    actual = path.resolve()
    if (actual.name not in {"aapt2", "aapt2.exe"} or
            actual.parent.parent.name != "build-tools" or actual.is_relative_to(root.resolve()) or
            not actual.is_file() or not os.access(actual, os.X_OK)):
        raise Blocked("reviewed external SDK aapt2 unavailable")
    return actual


def expected_package(package):
    if not package or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", package):
        raise Blocked("supply the expected variant application ID, including any debug suffix")
    return package


def integrity(apk):
    if apk.is_symlink() or not apk.is_file() or not apk.stat().st_size:
        raise Invalid("not a fresh nonempty regular APK")
    if apk.stat().st_size > MAX_APK:
        raise Blocked("APK exceeds this recipe's bounded inspection size")
    with zipfile.ZipFile(apk) as archive:
        members = archive.infolist()
        if len(members) > MAX_ENTRIES or sum(e.file_size for e in members) > MAX_EXPANDED:
            raise Blocked("archive exceeds this recipe's bounded inspection size")
        names = [e.filename for e in members]
        if len(set(names)) != len(names) or names.count("AndroidManifest.xml") != 1:
            raise Invalid("missing or duplicate members")
        if any(e.flag_bits & 1 or e.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
               for e in members):
            raise Invalid("encrypted or unsupported APK member")
        entry = archive.getinfo("AndroidManifest.xml")
        if not 8 < entry.file_size <= MAX_MANIFEST:
            raise Invalid("empty or oversized manifest")
        # Stream *every* member to EOF (CRC check), not just AndroidManifest.xml.
        bad = archive.testzip()
        if bad is not None:
            raise Invalid("APK member failed integrity check")
        manifest = archive.read(entry)
        if struct.unpack_from("<HHI", manifest) != (3, 8, len(manifest)):
            raise Invalid("manifest lacks binary Android XML header")
    # Inner binary XML semantics belong to the Android parser, not a header heuristic.


def verify(apk, aapt2, package, root):
    parser = approved_parser(aapt2, root)
    package = expected_package(package)
    if not apk.resolve().is_relative_to(root.resolve()):
        raise Invalid("APK is outside the selected project")
    integrity(apk)
    try:
        result = subprocess.run([str(parser), "dump", "badging", str(apk.resolve())],
                                cwd=root, capture_output=True, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Blocked("SDK parser unavailable or timed out") from exc
    if result.returncode:
        raise Invalid("SDK parser rejected APK; inspect the reviewed tool output before retry")
    ids = re.findall(r"(?m)^package: name='([^']+)'(?:\s|$)", result.stdout)
    if ids != [package]:
        raise Invalid("SDK parser did not identify the expected variant package")
    digest = hashlib.sha256()
    with apk.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"SDK-validated APK package {package} ({apk.stat().st_size} bytes, sha256 {digest.hexdigest()})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--aapt2", type=Path)
    parser.add_argument("--package")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        print(verify(args.apk, args.aapt2, args.package, args.project_root))
    except Blocked as exc:
        parser.exit(2, f"APK validation BLOCKED: {exc}\n")
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"APK validation failed: {exc}\n")


if __name__ == "__main__":
    main()
