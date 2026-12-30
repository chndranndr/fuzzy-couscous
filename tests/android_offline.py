"""Exercise the installed helper entry points. All hosts, wrappers and APKs here are synthetic."""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/kuskus/scripts"
# Guard the planner itself, including unexpected Python/native subprocess or network access.
GUARD = """
import os, runpy, sys
def deny(event, args):
    if (event.startswith(("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn"))
        or event in ("os.system", "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod",
                     "os.link", "os.symlink", "os.utime", "os.truncate")
        or event == "open" and (args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)
             or isinstance(args[0], str) and any(p in args[0].split(os.sep)
                 for p in (".env", "unrelated", "local.properties", "node_modules")))):
        raise AssertionError(f"unexpected planner effect/access: {event}")
sys.addaudithook(deny)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def write(root, rel, contents, executable=False):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")
    if executable:
        path.chmod(0o755)
    return path


PACKAGE = "com.example.fixture"


def manifest_fixture():
    """Minimal binary XML: UTF-8 string pool and balanced manifest/application nodes."""
    strings = [b"manifest", b"package", PACKAGE.encode(), b"application"]
    pool, offsets = b"", []
    for value in strings:
        offsets.append(len(pool))
        pool += bytes([len(value), len(value)]) + value + b"\x00"
    pool += b"\x00" * (-len(pool) % 4)
    start = 28 + 4 * len(strings)
    chunks = struct.pack("<HHIIIIII", 1, 28, start + len(pool), len(strings), 0, 0x100, start, 0)
    chunks += struct.pack("<" + "I" * len(offsets), *offsets) + pool

    def open_tag(name, attrs=b""):
        return (struct.pack("<HHIII", 0x102, 16, 36 + len(attrs), 1, 0xffffffff)
                + struct.pack("<IIHHHHHH", 0xffffffff, name, 20, 20, len(attrs) // 20, 0, 0, 0)
                + attrs)

    def close_tag(name):
        return struct.pack("<HHIIIII", 0x103, 16, 24, 1, 0xffffffff, 0xffffffff, name)

    attr = struct.pack("<IIIHBBI", 0xffffffff, 1, 2, 8, 0, 3, 2)
    chunks += open_tag(0, attr) + open_tag(3) + close_tag(3) + close_tag(0)
    return struct.pack("<HHI", 3, 8, len(chunks) + 8) + chunks


class AndroidRecipe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        host = Path(self.tmp.name)
        self.root = host / "workspace/mobile"
        self.env = {"HOME": str(host), "PATH": "", "JAVA_HOME": str(host / "jdk"),
                    "ANDROID_HOME": str(host / "sdk"), "GRADLE_USER_HOME": str(host / "gradle")}
        self.build = 'plugins { id("com.android.application") }\nandroid {\n compileSdk = 35\n buildToolsVersion = "35.0.0"\n}'
        write(self.root, "settings.gradle.kts", 'include(":app")\n')
        write(self.root, "app/build.gradle.kts", self.build)
        write(self.root, ".java-version", "17")
        write(self.root, ".env", "not planner input")
        self.marker = self.root / "EXECUTED"
        self.props = write(self.root, "gradle/wrapper/gradle-wrapper.properties",
                           "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.7-bin.zip\n")
        write(self.root, "gradle/wrapper/gradle-wrapper.jar", "fixture, not a real jar")
        self.launcher = write(self.root, "gradlew", f"#!{sys.executable}\nopen('EXECUTED','w').close()\n", True)
        if os.name == "nt":
            write(self.root, "gradlew.bat", "exit /b 1")
        self.parser = host / "sdk/build-tools/35.0.0/aapt2"
        self.parse_marker = host / "PARSER_EXECUTED"
        self.output = self.root / "app/build/outputs/apk/debug/app-debug.apk"

    def plan(self, module=None):
        args = [sys.executable, "-I", "-B", "-c", GUARD, str(SCRIPTS / "android_plan.py"), str(self.root)]
        if module:
            args.extend(["--module", module])
        result = subprocess.run(args, capture_output=True, text=True, env=self.env, check=True)
        self.assertFalse(self.marker.exists())
        return json.loads(result.stdout)

    def configure(self):
        jdk, sdk, cache = [Path(self.env[k]) for k in ("JAVA_HOME", "ANDROID_HOME", "GRADLE_USER_HOME")]
        for binary in ("java", "javac"):
            write(jdk, "bin/" + binary + (".exe" if os.name == "nt" else ""), "never execute", True)
        write(jdk, "release", 'JAVA_VERSION="17.0.12"\n')
        write(sdk, "platforms/android-35/android.jar", "fixture")
        if os.name == "nt":
            write(sdk, "build-tools/35.0.0/aapt2.exe", "fixture", True)
        else:
            # Controlled SDK parser stand-in: accept only the known structurally
            # valid fixture, reject opaque headers/empty chunks. Not Android proof.
            write(sdk, "build-tools/35.0.0/aapt2", f"""#!{sys.executable}
import sys, zipfile
from pathlib import Path
assert sys.argv[1:3] == ['dump', 'badging']
Path({str(self.parse_marker)!r}).touch()
with zipfile.ZipFile(sys.argv[3]) as z:
    if z.read('AndroidManifest.xml') != {manifest_fixture()!r}:
        sys.exit(1)
print("package: name='{PACKAGE}' versionCode='1'")
""", True)
        bucket = cache / "wrapper/dists/gradle-8.7-bin/bhs2wmbdwecv87pi65oeuq5iu"
        write(bucket, "gradle-8.7/lib/gradle-launcher-8.7.jar", "fixture")
        write(bucket, "gradle-8.7-bin.zip.ok", "")
        return bucket

    def test_inventory_is_repeatable_not_build_proof(self):
        self.configure()
        result = self.plan()
        self.assertEqual(result, self.plan())
        self.assertEqual(result["native_debug_task"], ":app:assembleDebug")
        self.assertFalse(result["build_proven"])
        self.assertEqual({x["status"] for x in result["prerequisites"].values()}, {"ready"})
        self.assertNotIn(str(self.tmp.name), json.dumps(result))

    def test_missing_is_a_delta_not_an_installer(self):
        facts = self.plan()["prerequisites"]
        self.assertEqual({x["status"] for x in facts.values()}, {"missing"})
        self.assertEqual(facts["sdk_platform"]["required"], "platforms;android-35")
        self.assertEqual(facts["gradle_wrapper"]["required"], "8.7")

    def test_mismatched_jdk_and_sdk_homes(self):
        self.configure()
        write(self.root, ".java-version", "21")
        self.env["ANDROID_SDK_ROOT"] = self.env["ANDROID_HOME"] + "-other"
        facts = self.plan()["prerequisites"]
        self.assertEqual(facts["jdk"]["status"], "incompatible")
        self.assertEqual(facts["sdk_platform"]["status"], "incompatible")
        self.assertEqual(facts["sdk_build_tools"]["status"], "unknown")

    def test_only_selected_module_and_no_secret_reads(self):
        write(self.root, "settings.gradle.kts", 'include(":app", ":unrelated")')
        write(self.root, "unrelated/build.gradle", "never read this")
        write(self.root, "local.properties", "do not open")
        self.assertEqual(self.plan()["target"], "unknown")
        selected = self.plan(":app")
        self.assertEqual(selected["prerequisites"]["sdk_platform"]["status"], "unknown")
        self.assertEqual(self.plan(":app/../unrelated")["target"], "unknown")

    def test_non_android_no_provisioning(self):
        write(self.root, "app/build.gradle.kts", 'plugins { id("java") } // id("com.android.application")')
        self.assertEqual(self.plan()["target"], "not_applicable")
        self.assertNotIn("prerequisites", self.plan())

    def test_computed_or_conflicting_requirements_are_not_guessed(self):
        write(self.root, "app/build.gradle.kts", self.build.replace("35\n", "35 + 1\n"))
        write(self.root, "gradle/gradle-daemon-jvm.properties", "toolchainVersion=21")
        facts = self.plan()["prerequisites"]
        self.assertEqual(facts["sdk_platform"]["status"], "unknown")
        self.assertEqual(facts["daemon_jdk"]["status"], "unknown")
        write(self.root, "app/build.gradle.kts", self.build.replace("35\n", "35\n compileSdk = 34\n"))
        self.assertEqual(self.plan()["prerequisites"]["sdk_platform"]["status"], "incompatible")

    def test_custom_distribution_and_wrong_cache_identity(self):
        cache = self.configure()
        cache.rename(cache.with_name("different-url"))
        self.assertEqual(self.plan()["prerequisites"]["gradle_wrapper"]["status"], "missing")
        self.props.write_text("distributionUrl=https://example.invalid/custom.zip")
        self.assertEqual(self.plan()["prerequisites"]["gradle_wrapper"]["status"], "unknown")

    @unittest.skipUnless(os.name == "posix", "POSIX symlink fixture")
    def test_indirect_project_paths_fail_closed(self):
        (self.root / "app/build.gradle.kts").unlink()
        (self.root / "app/build.gradle.kts").symlink_to(self.root / ".env")
        self.assertEqual(self.plan()["target"], "unknown")

    def prove(self, *, parser=True, package=PACKAGE):
        args = [sys.executable, "-I", "-B", str(SCRIPTS / "prove_debug_apk.py"), str(self.root),
                ":app", "app-debug.apk", "--package", package]
        if parser:
            args += ["--aapt2", str(self.parser)]
        return subprocess.run(args, env=self.env, text=True, capture_output=True)

    def check_artifact(self, *, package=PACKAGE):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "verify_debug_apk.py"),
                               str(self.output), "--project-root", str(self.root),
                               "--aapt2", str(self.parser), "--package", package],
                              env=self.env, text=True, capture_output=True)

    def test_launcher_daemon_compiler_and_bytecode_are_separate(self):
        self.configure()
        write(self.root, "gradle/gradle-daemon-jvm.properties", "toolchainVersion=21")
        write(self.root, "app/build.gradle.kts", self.build + '\\njava { toolchain { languageVersion = JavaLanguageVersion.of(21) } }\\nkotlin { jvmToolchain(21) }\\nsourceCompatibility = JavaVersion.VERSION_17')
        result = self.plan()
        self.assertEqual(result["prerequisites"]["jdk"]["status"], "ready")
        for key in ("daemon_jdk", "compiler_toolchain"):
            self.assertEqual(result["prerequisites"][key]["required"], ["21"])
            self.assertEqual(result["prerequisites"][key]["status"], "unknown")
        self.assertEqual(result["declared_source_or_bytecode_levels"], ["17"])
        self.assertEqual(result["unit_test_task_candidate"], ":app:testDebugUnitTest")

    def test_one_line_sdk_and_exact_jdk_selector(self):
        self.configure()
        write(self.root, ".java-version", "17.0.1")
        write(self.root, "app/build.gradle.kts", 'plugins { id("com.android.application") }\nandroid { compileSdk = 35 }')
        facts = self.plan()["prerequisites"]
        self.assertEqual(facts["sdk_platform"]["status"], "ready")
        self.assertEqual(facts["jdk"]["required"], "17.0.1")
        self.assertEqual(facts["jdk"]["status"], "incompatible")

    def test_unapplied_plugin_is_not_an_app(self):
        write(self.root, "app/build.gradle.kts", 'plugins { id("com.android.application") version "8.5.2" apply false }')
        self.assertNotIn("prerequisites", self.plan())

    def test_catalog_is_resolved_not_guessed_from_alias_name(self):
        build = self.build.replace('id("com.android.application")', 'alias(libs.plugins.our.mobile)')
        write(self.root, "app/build.gradle.kts", build.replace("35\n", "libs.versions.api.get().toInt()\n"))
        cat = '[versions]\napi = "35"\n[plugins]\nour-mobile = { id = "com.android.application", version = "8.5.2" }\n'
        write(self.root, "gradle/libs.versions.toml", cat)
        self.assertEqual(self.plan()["prerequisites"]["sdk_platform"]["required"], "platforms;android-35")
        write(self.root, "gradle/libs.versions.toml", cat.replace("com.android.application", "java-library"))
        self.assertNotIn("prerequisites", self.plan())

    def test_scoped_mapped_sibling_and_root_sdk_variable(self):
        write(self.root, "settings.gradle.kts", 'include(":app", ":unrelated")\nproject(":unrelated").projectDir = file("../unrelated")')
        write(self.root, "app/build.gradle.kts", self.build.replace("35\n", "rootProject.ext.compileSdkVersion\n"))
        write(self.root, "build.gradle", "apply from: 'variables.gradle'\n")
        write(self.root, "variables.gradle", "ext {\n compileSdkVersion = 35\n}\n")
        self.assertEqual(self.plan(":app")["prerequisites"]["sdk_platform"]["required"], "platforms;android-35")
        self.assertEqual(self.plan(":unrelated")["target"], "unknown")

    @unittest.skipUnless(os.name == "posix", "POSIX proof helper")
    def test_unprepared_host_does_not_start_wrapper(self):
        self.assertNotEqual(self.prove().returncode, 0)
        self.assertFalse(self.marker.exists())

    def fake_wrapper(self, mode):
        body = f"""#!{sys.executable}
import struct, sys, zipfile
from pathlib import Path
assert sys.argv[1:] == ['--offline', '--no-build-cache', '--rerun-tasks', ':app:assembleDebug']
Path('EXECUTED').touch()
apk = Path('app/build/outputs/apk/debug/app-debug.apk')
apk.parent.mkdir(parents=True, exist_ok=True)
mode = {mode!r}
manifest = {manifest_fixture()!r}
if mode == 'bogus':
    manifest = struct.pack('<HHI', 3, 8, 12) + b'test'
elif mode == 'empty-chunks':
    manifest = struct.pack('<HHI', 3, 8, 32) + b''.join(struct.pack('<HHI', i, 8, 8) for i in (1, 0x102, 0x103))
elif mode == 'malformed':
    manifest = b''
with zipfile.ZipFile(apk, 'w') as z:
    z.writestr('AndroidManifest.xml', manifest)
    z.writestr('classes.dex', b'fixture-dex-contents')
    z.writestr('assets/demo.txt', b'fixture-asset-contents')
if mode in ('corrupt-dex', 'corrupt-asset'):
    data = apk.read_bytes()
    old = b'fixture-dex-contents' if mode == 'corrupt-dex' else b'fixture-asset-contents'
    apk.write_bytes(data.replace(old, b'X' + old[1:]))
sys.exit(42 if mode == 'failed' else 0)
"""
        write(self.root, "gradlew", body, True)

    @unittest.skipUnless(os.name == "posix", "POSIX proof helper")
    def test_successful_build_needs_new_structurally_inspected_apk(self):
        self.configure()
        self.fake_wrapper("fixture")
        result = self.prove()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(PACKAGE, result.stdout)
        self.assertTrue(self.parse_marker.exists())
        self.assertIn(hashlib.sha256(self.output.read_bytes()).hexdigest(), result.stdout)
        self.assertEqual(self.check_artifact().returncode, 0)
        self.marker.unlink()
        stale = self.prove()
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("already exists", stale.stderr)
        self.assertFalse(self.marker.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX proof helper")
    def test_failed_build_or_bad_artifact_cannot_pass(self):
        self.configure()
        for mode in ("failed", "malformed", "bogus", "empty-chunks", "corrupt-dex", "corrupt-asset"):
            with self.subTest(mode=mode):
                self.fake_wrapper(mode)
                self.parse_marker.unlink(missing_ok=True)
                result = self.prove()
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("sha256", result.stdout)
                if mode in ("corrupt-dex", "corrupt-asset"):
                    # CRC failures must stop *before* calling the SDK parser.
                    self.assertFalse(self.parse_marker.exists())
                    import zipfile
                    with zipfile.ZipFile(self.output) as z:
                        self.assertEqual(z.testzip(), "classes.dex" if mode == "corrupt-dex" else "assets/demo.txt")
                if mode != "failed":
                    self.assertNotEqual(self.check_artifact().returncode, 0)
                self.output.unlink()
        self.launcher.write_text("#!" + sys.executable + "\\n# green task, no output\\n")
        self.assertNotEqual(self.prove().returncode, 0)

    @unittest.skipUnless(os.name == "posix", "POSIX proof helper")
    def test_missing_parser_blocked_and_wrong_package_rejected(self):
        self.configure()
        self.fake_wrapper("fixture")
        self.assertEqual(self.prove(parser=False).returncode, 2)
        self.assertFalse(self.marker.exists())
        self.parser.unlink()
        self.assertIn("BLOCKED", self.prove().stderr)
        self.assertFalse(self.marker.exists())
        self.configure()
        self.assertNotEqual(self.prove(package="com.example.other").returncode, 0)
        self.assertNotEqual(self.check_artifact(package="com.example.other").returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
