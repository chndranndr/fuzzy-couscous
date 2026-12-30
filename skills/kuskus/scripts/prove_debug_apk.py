"""Approved build only: require absent output, successful native task and inspectable APK."""
import argparse
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

# Load only the sibling installed with this skill, also under python -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from android_plan import Unknown, local, plan
from verify_debug_apk import Blocked, approved_parser, expected_package, verify


def prove(root, module, name, aapt2, package):
    if os.name != "posix":
        raise Unknown("POSIX proof helper only; use the native reviewed command on this host")
    inventory = plan(root, module, os.environ)
    if inventory["target"] != "android_application":
        raise Unknown("not a recognized application module; resolve the build manually")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.apk", name):
        raise Unknown("provide one expected debug APK basename, not a glob/path")
    directory = Path(*module.strip(":").split(":")) / "build/outputs/apk/debug"
    rel = directory / name
    if local(root, rel).exists():
        raise Unknown("expected APK already exists; use a clean disposable checkout (nothing removed)")
    parser = approved_parser(aapt2, root)
    expected_package(package)
    blockers = [k for k, v in inventory["prerequisites"].items() if v["status"] in {"missing", "incompatible"}]
    if blockers or inventory["prerequisites"]["gradle_wrapper"]["status"] != "ready":
        raise Unknown("resolve prerequisite delta before building: " + ", ".join(blockers or ["gradle_wrapper"]))
    # Declared separate Gradle JDKs need manual resolution on the approved host.
    # The planner cannot establish vendor/selection, so do not call them missing
    # or claim readiness. The explicit build is the first actual resolution check.
    task = inventory["native_debug_task"]
    subprocess.run(["./gradlew", "--offline", "--no-build-cache", "--rerun-tasks", task],
                   cwd=root, check=True)
    apk = local(root, rel)
    return f"{task}: {rel.as_posix()}; {verify(apk, parser, package, root)}; not installed or launched"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("module", help="e.g. :app")
    parser.add_argument("apk_basename", help="observed expected file in the selected module's debug output")
    parser.add_argument("--aapt2", type=Path, help="reviewed external SDK parser (not a project tool or PATH search)")
    parser.add_argument("--package", help="expected variant application ID")
    args = parser.parse_args()
    try:
        print(prove(args.root.resolve(), args.module, args.apk_basename, args.aapt2, args.package))
    except Blocked as exc:
        parser.exit(2, f"APK validation BLOCKED: {exc}\n")
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"APK proof failed: {exc}\n")


if __name__ == "__main__":
    main()
