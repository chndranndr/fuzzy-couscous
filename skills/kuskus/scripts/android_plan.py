"""Read-only hints for one selected Gradle build. Never evaluate Gradle or run a tool."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tomllib
from pathlib import Path


class Unknown(ValueError):
    pass


def local(root, rel):
    """For project inputs/outputs, reject aliases, traversal and special files."""
    path = root
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise Unknown("path outside selected build")
    for part in Path(rel).parts:
        path = path / part
        if path.is_symlink():
            raise Unknown("symlink in selected path; review mapping manually")
    return path


def read(root, rel):
    path = local(root, rel)
    if not path.exists():
        return ""
    if not path.is_file():
        raise Unknown("not a regular file: " + str(rel))
    with path.open("rb") as stream:
        data = stream.read(256 * 1024 + 1)
    if len(data) > 256 * 1024:
        raise Unknown("oversized declaration: " + str(rel))
    return data.decode("utf-8")


def gradle_text(root, stem):
    files = [stem + suffix for suffix in (".gradle", ".gradle.kts")
             if local(root, stem + suffix).exists()]
    if len(files) > 1:
        raise Unknown("competing Groovy and Kotlin declarations: " + stem)
    text = read(root, files[0]) if files else ""
    # Lex only the simple literal forms below. Keep quoted strings, drop comments.
    return re.sub(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",
                  lambda m: "\n" if m[0].startswith("/") else m[0], text, flags=re.S)


MODULE = r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]*)+"
APP = r"""(?:\bid\s*\(?\s*|\bapply\s+plugin:\s*)["']com\.android\.application["']\s*\)?"""
IGNORED = {"build", "node_modules", "vendor", "out", "target"}


def choose(root, wanted):
    settings = gradle_text(root, "settings")
    includes = []
    for line in settings.splitlines():
        if re.search(r"\binclude\b", line):
            match = re.fullmatch(r"\s*include\s*\(?\s*([\w:.,'\x22\s-]+?)\s*\)?\s*;?\s*", line)
            if not match:
                raise Unknown("dynamic or multiline include; inspect settings")
            for item in match[1].split(","):
                m = re.fullmatch(r"""\s*(["'])(:?[A-Za-z0-9_.:-]+)\1\s*""", item)
                if not m:
                    raise Unknown("computed module path")
                includes.append(":" + m[2].lstrip(":"))
    if wanted is None:
        if len(includes) > 1 or "includeBuild" in settings:
            raise Unknown("multiple modules/builds; pass the selected Gradle root and module")
        wanted = includes[0] if includes else ":"
    if wanted != ":" and (not re.fullmatch(MODULE, wanted) or wanted not in includes):
        raise Unknown("module not literally declared by selected settings")
    for line in settings.splitlines():
        if re.search(r"\b(?:projectDir|setProjectDir|includeFlat|buildFileName)\b", line):
            mapped = re.match(r"""\s*project\(\s*["'](:[\w:.-]+)["']\s*\)\.projectDir\s*=""", line)
            if not mapped or wanted == mapped[1] or wanted.startswith(mapped[1] + ":"):
                raise Unknown("custom directory/build mapping; inspect the selected target manually")
    parts = wanted.strip(":").split(":") if wanted != ":" else []
    if IGNORED.intersection(parts):
        raise Unknown("generated or vendor module not probed")
    stem = "/".join([*parts, "build"])
    return wanted, gradle_text(root, stem)


def fact(required, status, observed):
    return {"required": required, "status": status, "observed": observed}


def pin(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else None


def jdk(root, env):
    required = read(root, ".java-version").strip() or None
    if required and not re.fullmatch(r"(?:1\.)?\d+(?:[.+_-][\w.+-]+)?", required):
        return fact(None, "unknown", "unrecognized .java-version")
    home = env.get("JAVA_HOME")
    if not home:
        compiler = shutil.which("javac", path=env.get("PATH", ""))
        home = Path(compiler).resolve().parent.parent if compiler else None
    if not home:
        return fact(required, "missing", "no JAVA_HOME or javac on PATH")
    root = Path(home)
    java = "java.exe" if os.name == "nt" else "java"
    if not all((root / "bin" / name).is_file() and os.access(root / "bin" / name, os.X_OK)
               for name in (java, java.replace("java", "javac"))):
        return fact(required, "missing", "selected home lacks executable java or javac")
    actual = re.search(r'(?m)^JAVA_VERSION="([0-9][\w.+_-]*)"\s*$', read(root, "release"))
    if not actual or not required:
        return fact(required, "unknown", "JDK " + (actual[1] if actual else "version unknown")
                    + "; cannot compare declaration with selected JDK")
    # A major-only selection permits patch updates; a more specific selector
    # must match to its full component boundary, not just its major.
    observed = actual[1].removeprefix("1.")
    selector = required.removeprefix("1.")
    compatible = re.fullmatch(re.escape(selector) + r"(?:[.+_-].+)?", observed)
    return fact(required, "ready" if compatible else "incompatible", "JDK " + actual[1])


def toolchain_fact(versions, launcher):
    # Daemon and compiler may use different installations than the launcher.
    # Without evaluating Gradle's selection, another JDK neither contradicts
    # the launcher nor proves that the correct toolchain is installed.
    values = sorted(set(versions))
    return fact(values or None, "unknown",
                "Gradle selection not evaluated; launcher observation: " + launcher["observed"])


def gradle_jdks(root, build, launcher):
    facts = {}
    daemon = read(root, "gradle/gradle-daemon-jvm.properties")
    if daemon:
        versions = re.findall(r"(?m)^\s*toolchainVersion\s*=\s*(\d+)\s*$", daemon)
        facts["daemon_jdk"] = toolchain_fact(versions, launcher)
    patterns = r"(?:jvmToolchain\s*\(\s*|JavaLanguageVersion\.of\s*\(\s*)(\d+)\s*\)"
    versions = re.findall(patterns, build)
    if re.search(r"\b(?:jvmToolchain|toolchain|JavaLanguageVersion)\b", build):
        facts["compiler_toolchain"] = toolchain_fact(versions, launcher)
    return facts


def wrapper(root, env):
    props = read(root, "gradle/wrapper/gradle-wrapper.properties")
    launcher = "gradlew.bat" if os.name == "nt" else "gradlew"
    urls = re.findall(r"(?m)^\s*distributionUrl\s*=\s*(\S+)\s*$", props)
    url = pin(urls)
    match = re.fullmatch(r"https://services\.gradle\.org/distributions/(gradle-(\d+(?:\.\d+)+)-(bin|all))\.zip",
                         url.replace("\\:", ":") if url else "")
    declared = match[2] if match else None
    files = [local(root, f) for f in (launcher, "gradle/wrapper/gradle-wrapper.jar")]
    if not all(f.is_file() and f.stat().st_size > 0 for f in files) or not props:
        return fact(declared, "missing", "wrapper files incomplete")
    if os.name != "nt" and not os.access(local(root, launcher), os.X_OK):
        return fact(declared, "incompatible", "wrapper launcher not executable")
    if not match:
        return fact(None, "unknown", "custom, dynamic or conflicting distribution")
    defaults = {"distributionBase": "GRADLE_USER_HOME", "distributionPath": "wrapper/dists",
                "zipStoreBase": "GRADLE_USER_HOME", "zipStorePath": "wrapper/dists"}
    if any(defaults[k] != v.strip() for k, v in re.findall(
            r"(?m)^\s*(distributionBase|distributionPath|zipStoreBase|zipStorePath)\s*=([^\n]+)$", props)):
        return fact(declared, "unknown", "non-standard wrapper cache layout")
    # Gradle PathAssembler uses the base36 MD5 of the distribution URI as a
    # *directory label*, not an integrity check. Do not reuse another URL's cache.
    number = int(hashlib.md5(match[0].encode("ascii"), usedforsecurity=False).hexdigest(), 16)
    bucket = ""
    while number:
        number, digit = divmod(number, 36)
        bucket = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + bucket
    cache = Path(env.get("GRADLE_USER_HOME") or Path.home() / ".gradle") / "wrapper/dists" / match[1] / bucket
    launcher_jar = cache / ("gradle-" + declared) / "lib" / ("gradle-launcher-" + declared + ".jar")
    ready = launcher_jar.is_file() and launcher_jar.stat().st_size > 0 and (cache / (match[1] + ".zip.ok")).is_file()
    return fact(declared, "ready" if ready else "missing",
                "matching local distribution candidate" if ready else "no matching unpacked distribution found")


def catalog_entry(root, section, accessor):
    catalog = tomllib.loads(read(root, "gradle/libs.versions.toml")).get(section, {})
    if isinstance(catalog, dict):
        return next((v for k, v in catalog.items() if re.sub("[-_.]", ".", k) == accessor), None)
    return None


def application(root, build):
    if re.search(r"""(?m)^\s*apply\s+plugin:\s*["']com\.android\.application["']\s*;?\s*$""", build):
        return True
    for block in re.findall(r"(?m)^\s*plugins\s*\{([^{}]*)\}", build):
        for line in re.split("[;\n]", block):
            if re.search(r"\bapply\s+false\b", line):
                continue
            if re.fullmatch(APP + r"""(?:\s+version\s+["'][\w.-]+["'])?(?:\s+apply\s+true)?""", line.strip()):
                return True
            alias = re.fullmatch(r"alias\(libs\.plugins\.([A-Za-z0-9.]+)\)", line.strip())
            if alias:
                plugin = catalog_entry(root, "plugins", alias[1])
                if isinstance(plugin, dict) and plugin.get("id") == "com.android.application":
                    return True
    return False


def sdk(root, build, env):
    # Only whole literal assignments, not expressions starting with a number.
    values = re.findall(r"(?m)(?:^|[;{])\s*compileSdk(?:Version)?\b\s*(?:=\s*)?([^\n;}]+)", build)
    values = [v.strip() for v in values]
    values = [v[1:-1].strip() if v.startswith("(") and v.endswith(")") else v for v in values]
    version = pin(values)
    if version == "rootProject.ext.compileSdkVersion":
        root_build = gradle_text(root, "build")
        sources = [root_build]
        if re.search(r"""(?m)^\s*apply from:\s*["']variables\.gradle["']\s*$""", root_build):
            sources.append(gradle_text(root, "variables"))
        version = pin(re.findall(r"(?m)^\s*compileSdkVersion\s*=\s*(\d{1,3})\s*;?\s*$", "\n".join(sources)))
    elif version and (m := re.fullmatch(r"libs\.versions\.([A-Za-z0-9.]+)\.get\(\)\.toInt\(\)", version)):
        v = catalog_entry(root, "versions", m[1])
        version = v if isinstance(v, str) else None
    if version and not re.fullmatch(r"\d{1,3}", version):
        version = None
    req = "platforms;android-" + version if version else None
    homes = [Path(env[k]).resolve() for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if env.get(k)]
    if len(set(homes)) > 1:
        return fact(req, "incompatible", "ANDROID_HOME and ANDROID_SDK_ROOT disagree")
    if local(root, "local.properties").exists():
        return fact(req, "unknown", "local.properties may override SDK selection; not read")
    if len(set(values)) > 1:
        return fact(None, "incompatible", "conflicting compileSdk declarations")
    if not req:
        return fact(None, "unknown", "compileSdk not a single supported literal")
    if not homes:
        return fact(req, "missing", "no SDK selected in environment")
    platform = homes[0] / "platforms" / ("android-" + version) / "android.jar"
    found = platform.is_file() and platform.stat().st_size > 0
    return fact(req, "ready" if found else "missing", "platform android.jar " + ("present" if found else "missing"))


def plan(root, wanted, env):
    module, build = choose(root, wanted)
    if not application(root, build):
        # Gradle plugins, catalogs and conventions are executable; absence of a
        # recognized declaration is not generally evidence of a non-Android build.
        known_other = re.search(r"""(?:id\s*\(?\s*["'](?:java|application|com\.android\.library)["']|^\s*java\s*$)""",
                                build, re.M)
        absent = not build and not any(local(root, f).exists() for f in ("settings.gradle", "settings.gradle.kts"))
        return {"target": "not_applicable" if absent or (known_other and not re.search("alias|apply from", build)) else "unknown",
                "reason": "no literal application plugin in selected build; no Android host probes"}
    facts = {"jdk": jdk(root, env), "gradle_wrapper": wrapper(root, env), "sdk_platform": sdk(root, build, env)}
    facts.update(gradle_jdks(root, build, facts["jdk"]))
    tools = re.findall(r"""(?m)^\s*buildToolsVersion\s*(?:=\s*)?\(?["'](\d+\.\d+\.\d+)["']\)?\s*;?\s*$""", build)
    version = pin(tools)
    sdkhome = env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT")
    if version and sdkhome and facts["sdk_platform"]["status"] not in ("unknown", "incompatible"):
        binary = Path(sdkhome) / "build-tools" / version / ("aapt2.exe" if os.name == "nt" else "aapt2")
        facts["sdk_build_tools"] = fact(version, "ready" if binary.is_file() and binary.stat().st_size and os.access(binary, os.X_OK)
                                        else "missing", "aapt2 executable check")
    else:
        facts["sdk_build_tools"] = fact(version, "unknown", "verify selected build tools / AGP default")
    prefix = module.rstrip(":") + ":"
    return {"target": "android_application", "module": module, "prerequisites": facts,
            "declared_source_or_bytecode_levels": sorted(set(re.findall(
                r"(?:sourceCompatibility|targetCompatibility)\s*=?\s*JavaVersion\.VERSION_(\d+)\b", build))),
            "native_debug_task": prefix + "assembleDebug",
            "unit_test_task_candidate": prefix + "testDebugUnitTest", "build_proven": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="selected Gradle build root, not a recursive workspace scan")
    parser.add_argument("--module", help="literal Gradle path, e.g. :app (quote in your shell)")
    args = parser.parse_args()
    try:
        if not args.root.is_dir():
            raise Unknown("selected Gradle root does not exist")
        result = plan(args.root.resolve(), args.module, os.environ)
    except (ValueError, OSError) as exc:
        result = {"target": "unknown", "reason": exc.args[0] if isinstance(exc, Unknown) else "unreadable declaration"}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
