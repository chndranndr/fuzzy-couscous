# Android: one debug APK, one selected Gradle build

Load only for an Android artifact or setup request. A build recipe in Git describes a requirement. It doesn't tell you which tools this host has or whether yesterday's APK builds today.

## Plan without running the project

Start with the requested package's native instructions, wrapper and CI. In a monorepo pass the selected Gradle root (e.g. `products/mobile/android`), **not** the workspace; do not search sibling packages to find a better match. Reuse an existing native command instead of generating another task runner.

Optional on a host with Python 3.11+: from a trusted Kuskus installation, run the [planner](../scripts/android_plan.py) in isolated, no-bytecode mode:

```sh
python -I -B "$KUSKUS_DIR/scripts/android_plan.py" products/mobile/android --module :app
```

`KUSKUS_DIR` here denotes the installed **skill directory**, not the target checkout. No Python? Perform the same inspection by hand; don't install a runtime just for discovery. Omit the module only when a single root/module is unambiguous. JSON is a host observation for this conversation, not a receipt; exit 0 means inspection finished, **not** that a build would pass.

| Signal | Read it as |
| --- | --- |
| Selected settings and module build file | Literal application plugin or resolved default catalog alias; library, unknown layout, custom convention or ambiguous modules do not justify provisioning. Read the intended mapping rather than guessing. |
| JDK | Compare the launcher selection (.java-version, JAVA_HOME or PATH) with the selected JDK's release file plus java and javac. Separate declared Gradle daemon and compiler toolchains; another JDK requirement is not a conflict with the launcher, and alternate installations/Gradle selection remain unknown until verified. Source/target bytecode levels are not JDK pins. Check AGP/Gradle compatibility before making a change; the planner is **not** a compatibility matrix. |
| Wrapper | Look for the checked-in launcher/JAR, pinned distribution and matching local unpacked cache. A cache marker is a reuse lead, not an integrity check; verify the wrapper/source, checksum and permissions. A system Gradle of another version is not a substitute. |
| SDK | Match compileSdk to the SDK platform android.jar, and any explicit build-tools pin to a local tool. Conflicting homes or an opaque local.properties need resolution. Never open a likely secret to improve the report. No device or emulator is needed to build. |
| Unsupported evidence | Dynamic Gradle expressions, dependencies, custom catalogs/layouts, license acceptance, and installed binaries' integrity cannot be settled by file inspection. Report unknown, name the specific declaration or approved check needed, and avoid a speculative install. |

`ready` means the **named local indicators** matched, not that binaries ran or all dependencies exist. `missing` refers to the selected locations, `incompatible` to an observed disagreement, `unknown` to insufficient evidence. None is a new manifest status. A real target can have a documented working command and still be blocked on this host.

## Approve only the delta

First reuse already compatible JDK, SDK packages, pinned wrapper/distribution and dependency caches; no system upgrades. Identify source/version (vendor JDK, official Gradle distribution, Google SDK package IDs), local destination, disk/network cost or unknown size, dependency/cache effects and cleanup. Prefer an isolated host or user-scoped location. Ask before a download, license acceptance, elevation, account or device operation. If refused, report the affected component and what can still be checked offline. Don't try a different installer. Do not auto-install Python, add Android Studio, start a service or run a repository setup script during inspection.

After owner approval and review of the wrapper, build logic/plugins and dependency sources, run the native path in a disposable, scoped environment with no credentials. Gradle's `--offline` is **not** a network sandbox: the wrapper, plugins or repository code may still try the network. Enforce no-network separately if that is the approved boundary.

## Prove the artifact and leave a local handoff

On POSIX, for a conventional unflavored debug module use the [proof helper](../scripts/prove_debug_apk.py) **only as an approved build**, never from planning, status, or doctor. Supply the expected basename from the native build. It refuses a pre-existing expected output, known missing/conflicting prerequisites or an unrecognized wrapper cache. Resolve unknown component requirements manually before use. It runs only the selected wrapper debug task, checks every ZIP member's integrity within explicit size/count bounds, and invokes an explicitly approved external SDK `aapt2 dump badging` to identify the expected variant package. It reports size and SHA-256 **only** after these gates pass. A header or nonempty manifest alone is insufficient. A missing trusted parser or unresolved expected application ID blocks artifact validation (exit 2). This is not a signature, runtime or device test.

```sh
# AAPT2 points to the reviewed installed SDK build-tools parser outside the project.
# PACKAGE is the expected debug applicationId, including any suffix, from project configuration.
python -I -B "$KUSKUS_DIR/scripts/prove_debug_apk.py" products/mobile/android :app app-debug.apk --aapt2 "$AAPT2" --package "$PACKAGE"
```

Use a clean disposable checkout (including required owned inputs) for fresh proof; do not delete or overwrite a stale artifact or clean someone's dirty tree. A zero exit with no artifact, broken ZIP, or a failed build followed by a plausible old file is not success. For variants, custom output layouts or another OS, adapt the **native** path rather than using this helper indiscriminately.

Leave the resolved Gradle root, module/variant, native command, output, expected package, verification and remaining gaps in the existing project guide/task runner. Reuse a native validator if it enforces the same bounded member integrity and trusted package parser gate; otherwise, with approval, copy the standalone [APK verifier](../scripts/verify_debug_apk.py) to a repository-local scripts directory. It has no Kuskus imports or provider dependencies. A second agent without the shared skill can use the same gate. Do not weaken it to ZIP presence/CRC alone. The verifier needs the operator-reviewed absolute path to an installed, external SDK `build-tools/<version>/aapt2` (no PATH or repository script fallback); choose from the approved SDK, not from project-provided executable paths. Record package/variant and stable tool version, not machine paths. If the parser cannot run or the artifact exceeds the helper's inspection limits, report BLOCKED. Replace this conventional `:app` example with observed project commands.

```sh
# From the selected Gradle root in a clean, approved disposable directory:
set -eu
apk=app/build/outputs/apk/debug/app-debug.apk
test ! -e "$apk" && test ! -L "$apk" || exit 1
./gradlew --offline --no-build-cache --rerun-tasks :app:assembleDebug
python -I -B scripts/verify_debug_apk.py "$apk" --project-root "$PWD" --aapt2 "$AAPT2" --package "$PACKAGE"
```

- **Build/package:** The native debug assemble task already packages the APK. For a second session, reuse the toolchain and caches but use a fresh output; compare tracked state before and after. No release key or store publication.
- **Unit tests:** for a conventional debug app the candidate `./gradlew --offline :app:testDebugUnitTest` is separate from assembly. Confirm the existing task after approved toolchain setup; record pass/fail, unsupported, or not run, rather than inferring success from an APK. Use the actual variant/test task when different.
- **Local deployment, separately approved:** with an explicitly identified disposable target and local SDK platform-tools, use `adb -s "$SERIAL" install -r "$apk"`. Replacing an installed app changes the device. Don't select the first device, persist its ID, or auto-uninstall someone else's app.
- **Smoke:** Only when authorized for that target, `adb -s "$SERIAL" shell am start -W -n "$COMPONENT"` with the actual launchable component. Verify the requested screen/interaction via the project's existing test and capture the result. A launch status alone does not prove the journey. Otherwise label runtime/deploy untested.

Real acceptance is an observed build on a compatible host followed by a fresh agent finding and repeating the native path without reinstalling or changing tracked files. Record commands actually run and blockers separately from fixture results. No elapsed-time, success-rate or savings claim without comparable observations.
