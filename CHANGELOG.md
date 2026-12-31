# Changelog

All notable changes to this project will be documented in this file.
Follows [Keep a Changelog](https://keepachangelog.com/) conventions.

## [Unreleased]

## [0.4.7] - 2026-12-31

### Fixed
- `update` in an env whose locked libraries weren't installed replaced the env's library list
  with just the updated library and its dependencies, and exited 0. The re-capture after the
  update records what's installed, and the 0.4.5 guard only caught an env with nothing
  installed. `update` now refuses such an env before changing anything, naming the libraries
  and saying to run `pio-lock restore -e <env>` first; `--dry-run` warns.

## [0.4.6] - 2026-12-17

### Fixed
- `restore` left a library that was already installed at another version in place, for example
  one a build or `pio pkg install` had installed before restore by resolving a dependency's
  range to the newest release. PlatformIO then installed the locked version beside it as
  `<name>@<version>`, so both copies were built and the next `capture` locked both. `restore`
  now removes the other copies first, so the locked version lands in its locked directory. A
  library the lock lists more than once keeps all its copies.

## [0.4.5] - 2026-11-18

### Fixed
- `capture` in a fresh clone, before any library was installed, locked each env as having no
  libraries, replacing the committed list. It printed only a warning that
  `.pio/libdeps/<env>` doesn't exist, and exited 0. An env with `lib_deps` but no installed
  libraries is now an error, and nothing is written: run `pio-lock restore` (or
  `pio pkg install`) first. `symlink://` entries and pio-lock itself don't count, since they
  aren't installed into `.pio/libdeps`.
- `check` passed such a lock, because the lock and the disk agreed on having no libraries. An env
  whose lock has no libraries while `lib_deps` lists some is now reported as drift.
- `restore` installed git libraries as `<url>#<sha>`. PlatformIO treats a git library as
  installed only when its recorded URL equals the `lib_deps` entry, ref included, so a later
  `pio pkg install` or build installed each one again and moved restore's copy to
  `<name>@src-<hash>`; `capture` then locked both. A git library listed in `lib_deps` is now
  installed by that entry and checked out at the locked commit in place.
- `restore` skipped `file://` libraries, so `capture` after `restore` dropped them from the
  lock. `file://` entries in `lib_deps` are now installed as declared.

## [0.4.4] - 2026-11-18

### Fixed
- `pio.lock.ini` pinned git platforms and platform packages to a 7-digit commit
  (`…arduino-esp32.git#15777c8`), taken from PlatformIO's `+sha.<rev>` version suffix.
  PlatformIO installs a git pin with `git fetch --depth=1 origin <rev>`, which needs the full
  commit, so a locked build failed with "couldn't find remote ref". `capture` now reads the full
  commit from the installed clone and records it as `sha`; `pio.lock.ini` and `restore` pin to
  it. A lock without `sha` (0.4.3 or earlier) keeps the requested ref, with a warning to run
  `capture` again.

## [0.4.3] - 2026-11-14

### Fixed
- `restore` failed on platform packages locked from a URL, such as pioarduino's
  `framework-arduinoespressif32` release archive: it ran `pio pkg install --tool "name @ <url>"`,
  which PlatformIO rejects ("VCS: Unknown repository type"). It now passes the bare URL (pinned
  to the locked commit for git URLs). `pio.lock.ini` keeps the `name @ <url>` form, which
  `platform_packages` needs.

## [0.4.2] - 2026-11-14

### Fixed
- Packages installed from a local path were locked with that path as their source. pioarduino
  unpacks its toolchains and tools under `<core_dir>/tools` and registers them as `file://`
  packages, so the lock recorded `file:///Users/<you>/.platformio/tools/toolchain-…`: a path
  that differs between machines and core directories. They are now locked by name and version
  with `"local": true`, plus `platform_url`, the URL the platform's `platform.json` declares for
  that version (read from the file on disk, since pioarduino rewrites it in memory). They stay
  out of `pio.lock.ini`, because the locked platform installs them itself. Locks written by 0.4.x
  keep working; run `capture` again to drop the paths.
- In release mode a missing or stale `build_snapshot.json` stopped the build even on a clean
  tree, so a fresh clone (or CI) couldn't build a release until someone ran `snapshot-capture`.
  On a clean tree the snapshot is now derived from HEAD's commit time, which is the same on
  every machine. A dirty tree still fails, because its epoch would be the current time.
  `build_snapshot.json` is not meant to be committed unless it is pinned; the README now says so.

### Added
- `capture` notes git libraries whose `lib_deps` spec follows a branch or the default branch:
  it locks the commit that is installed, which may be behind the branch head. The note points to
  `pio-lock outdated` and `pio-lock update`.

## [0.4.1] - 2026-11-14

### Fixed
- `capture` recorded a platform package under the owner named in the platform's `platform.json`
  rather than the owner of the copy actually installed. With pioarduino, `tool-scons` was locked
  as `pioarduino/tool-scons@4.40801.0` (PlatformIO Core installs `platformio/tool-scons`), a
  package no registry has, so `restore` and every build using the generated `pio.lock.ini`
  failed with `UnknownPackageError`. The lock now describes the installed copy; `platform.json`'s
  owner is used only when the installed copy records none.
- `check` and the build-time check passed a lock like that, because they matched the package by
  name and version alone. A locked owner must now match the installed copy's, and the mismatch is
  reported: `package tool-scons: locked as pioarduino/tool-scons@4.40801.0, but the installed copy
  is platformio/tool-scons; run capture --install`. **Fix** for locks written by 0.4.0: run
  `pio-lock capture -e <env>` again and commit `pio.lock.json` and `pio.lock.ini`.

## [0.4.0] - 2026-11-12

pio-lock now locks each env's platform and platform packages as well as its libraries, can be
set up with a `lib_deps` line alone, and records the git ref you asked for. See the README's
"Pinning the platform", "What a plain `pio run` pins" and "Updating" sections.

### Breaking
- **Lockfile format v2.** `pio.lock.json` gains `lockfile_version: 2` and a per-env `platform`
  object (spec, resolved name/version/source and the packages the env uses). The top-level
  `global_packages` and `platform_url` keys are removed. v1 files are still read (libraries work
  as before; platform checks are skipped with a hint). **Fix:** re-run
  `pio-lock capture -e <env>` (or `pio run -t lock-capture`) and commit `pio.lock.json` and the
  new `pio.lock.ini`.
- **`update` applies by default.** It installs the newer versions, re-captures the lock, and
  rewrites versions in `platformio.ini` that move within your declared range. Use `--dry-run` to
  preview or `--lock-only` to leave `platformio.ini` alone. `--apply` is accepted as a deprecated
  no-op. No `.bak` files are written any more.
- **Drift fails release builds.** When pio-lock is loaded in a build, it compares the env with
  `pio.lock.json` on every build. In release mode (`PIO_RELEASE_BUILD=1`,
  `custom_reproducible_release = true`, or a pinned snapshot) library or platform drift stops
  the build. **Fix** (to keep 0.3.x behaviour): `PIO_LOCK_DRIFT=warn` or
  `custom_pio_lock_drift = warn`.
- A config file read after `pio.lock.ini` that sets `platform` or `platform_packages` for a
  locked env is an error (drift). **Fix:** move `pio.lock.ini` last in `extra_configs`, or allow
  it with `PIO_LOCK_ALLOW_OVERRIDE=1` / `custom_pio_lock_allow_override = true`.

### Added
- Platform locking: `capture` records each env's platform (registry `<owner>/<name>@<version>`,
  git/URL platforms pinned to the resolved commit) and the packages it uses, and writes
  `pio.lock.ini`. Include it with `[platformio] extra_configs = pio.lock.ini` and a plain
  `pio run` uses the locked platform and packages. Your own `platform_packages` are kept at their
  exact versions; packages installed from local `file://` paths are recorded and checked but
  left out of `pio.lock.ini`.
- `pio-lock init` adds `pio.lock.ini` to `extra_configs` (`--dry-run` previews).
- `capture --install` installs an env's platform (and the packages it needs) from
  `platformio.ini` when it isn't installed, then captures it. With `pio.lock.ini` included this
  is how a changed `platform =` gets into the lock: `pio pkg install -e <env>` installs the
  locked platform instead. `update` installs the platforms it moves to the same way, once per
  env (envs sharing a platform can need different packages), and fails if a moved env's
  platform still doesn't resolve rather than keep its old lock. A failure inside PlatformIO's
  install is reported as `installing platform for env '<env>' failed`, exit 1.
- `check` and `restore` cover the platform and its packages; `restore` installs them before the
  libraries. `check --warn-only` reports drift as warnings and exits 0.
- Build-time drift check: library drift, platform drift, a stale lock (`platform =` or
  `platform_packages` changed since capture) and a PlatformIO Core version mismatch (warning
  only). Outside release mode drift warns; in a terminal the build asks whether to continue
  (also in IDE task terminals — `PIO_LOCK_DRIFT=warn` skips the prompt). An env missing from the
  lock prints a hint; with a v1 lock or without the `pio.lock.ini` include, libraries are still
  checked and the platform is skipped with a hint (`pio-lock check` does the same). `clean`,
  `cleanall` and `fullclean` skip the checks.
- `lib_deps` alone sets pio-lock up: `library.json` loads `pio_lock.py` as the library's
  extra script. pio-lock is loaded once per build, however many entry points name it.
- `pip install pio-lock` gives a `pio-lock` command. When `platformio` isn't importable from
  that Python, it re-runs itself under PlatformIO's Python (found with `pio system info`); if
  that fails it locks libraries only and says how to install into PlatformIO's Python.
- Git ref tracking: git libraries record the requested `ref` and `ref_type`. `outdated` reports
  branches whose head moved past the locked commit, newer tags, newer registry platforms and
  newer release URLs.
- `update` moves the lock: bare specs and branch refs move only the lock; versions within
  range also rewrite the ini in the style written (`^1.8.3` → `^1.8.5`); exact pins move within
  the same major; `--beyond-range` crosses the declared range; specs it can't rewrite are
  reported for a hand edit; edits to a section shared with other envs name those envs. Old git
  checkouts are removed after a move. With `--lock-only`, a library is never moved outside what
  its `lib_deps` spec allows (past the range, off an exact pin, or to another git tag) — a plain
  `pio run` would install a second, matching copy — and the move is reported instead. An env
  whose `platform =` changed since capture records the platform it now resolves to (or keeps its
  old lock with a `capture --install` hint), never the new spec at the old version. This follows
  pnpm / Yarn 2+ rather than Cargo / npm.
- `capture -e <env>` updates only that env's entries and prunes envs no longer in
  `platformio.ini`; pio-lock itself is left out of the library list. If PlatformIO's internals
  are incompatible, the previous platform lock is kept with a warning.
- Duplicate library copies are reported. Installed duplicates (several copies of one library in
  `.pio/libdeps/<env>`, matched by manifest name or git URL) warn in `capture`, `restore`,
  `check` and the build, with who requested each copy and which `library.json` pins a
  dependency exactly. Linked duplicates (two copies built into one image) are checked just
  before linking and fail a locked project's release build under the drift policy (without
  `pio.lock.json` they warn). See the README's "Duplicate
  library copies".
- Each locked library records its libdeps directory as `dir`.
- `-d/--project-dir` is accepted after the subcommand as well as before it.
- The `lock-*` targets now act on the env being built (`pio run -e <env> -t lock-capture`), so
  another env's missing platform can't fail them. Without `-e`, PlatformIO runs them for each
  env in `default_envs` (every env when it is unset) that loads pio-lock; to cover every env,
  pass each `-e` or use the CLI (`pio-lock capture -e a -e b`). (0.3.x acted on every env each
  time.)
- Every command checks PlatformIO's internals once at the start, so an unsupported Core is
  reported once, by the first missing piece.
- Integration tests build real projects on the `native` platform; CI tests PlatformIO 6.1.18,
  6.2.x and latest, plus a weekly run. `make test-pio PIO=<version>` runs them locally against
  any PlatformIO version in isolated directories.

### Fixed
- In release mode with no `build_snapshot.json`, `pio run -t snapshot-capture` (the fix the
  error message suggests) failed with the same error.
- Requesting a `lock-*` or `snapshot-*` target no longer runs the build-time checks or rewrites
  `build_snapshot.json` first, which hid the staleness `snapshot-check` exists to report.
- An unparsable `platformio.ini` gives an error message instead of a traceback.
- `capture` no longer crashes when the `pio` CLI isn't on `PATH`.
- An unreadable `pio.lock.json` (for example a merge conflict) no longer crashes: `capture`
  replaces it with a warning; `check`, `restore`, `outdated` and `update` exit 1 with
  `pio.lock.json is unreadable`.
- `outdated` and `update` read `platformio.ini` independently of the working directory and take
  `libdeps_dir` from `[platformio]`.
- `check` compared every lock entry of a library installed twice against the first directory
  found, giving a permanent `DRIFT: … expected <version>` (or a SHA that depended on directory
  order); duplicated libraries now get the duplicate warning instead, and entries are compared
  against their recorded `dir` when it exists.
- `capture` skipped every `<name>@src-<hash>` directory, so a git library installed only there
  was missing from the lock; these checkouts are now recorded.

### Deprecated
- The `lib_deps` + `extra_scripts = pre:${PROJECT_LIBDEPS_DIR}/${PIOENV}/pio-lock/pio_lock.py`
  combination. The `lib_deps` line now loads pio-lock by itself; the `pre:` line keeps working
  but prints a note that it can be removed. Copy-into-project `pre:` lines are unaffected.

### For integrators
- pioarduino and other platforms that `import pio_lock`: `register_pio_targets(env)` is
  unchanged. A second load in the same build (for example `custom_pio_lock` plus a `lib_deps`
  line) is skipped with a message.
- The lockfile format changed (see Breaking). The Python API and lockfile format aren't
  guaranteed stable before 1.0 — pin the pio-lock version you integrate with.

## [0.3.0] - 2026-11-10

### Changed
- The build snapshot takes `SOURCE_DATE_EPOCH` from the HEAD commit's committer time on a clean
  tree, so two machines building the same commit stamp the same time. A dirty tree (or no git)
  falls back to the current time and prints `non-reproducible: ...`.
- Untracked files no longer make the tree dirty.
- Snapshots record `epoch_source` (`commit` or `time`). A snapshot whose source no longer fits the
  tree (including one written by 0.2.x) is regenerated.
- The snapshot's epoch overrides any `SOURCE_DATE_EPOCH` already set in the environment.
- `snapshot-check` applies the same staleness rule as the build, so a 0.2.x snapshot reports STALE.
  In release mode a snapshot stale only by its epoch source says so, rather than showing two
  identical commits.

## [0.2.0] - 2026-05-05

### Fixed
- `restore` no longer passes `--skip-dependencies` to `pio pkg install`. On a
  clean environment, transitive dependencies of locked libraries now install
  correctly — `lock-restore` can bootstrap a fresh checkout.
- `update` no longer rewrites spec strings that appear outside `lib_deps`
  blocks. Identical strings in comments, `build_flags`, or other options
  are left untouched. Substitutions are now scoped via a regex that matches
  `lib_deps = …` blocks only.
- Snapshot and lockfile writes are now atomic (tempfile + `os.fsync` +
  `os.replace`, with cleanup on failure). An interrupted write can no
  longer leave a half-written JSON file.
- `_parse_version_tuple` accepts pre-release and build suffixes
  (`54.03.20-rc1`, `v2.0.0+build5`); previously these returned `None`,
  silently hiding the tag from update detection.
- `_check_platform` now reports cross-major releases as a distinct
  `major_update_available` status with a `!!` marker instead of silently
  ignoring them. `outdated` returns exit code 1 when a cross-major update
  exists.
- Pre-release ordering: `_check_tag_dep` and `_check_platform` now compare
  versions via a sort key that ranks `rc1 < rc2 < stable`, so a prerelease
  pin can advance to a newer prerelease, and a stable pin is never
  promoted onto a pre-release tag.

### Added
- New integration fixture `messy-ini-multi-env` exercising multi-env
  `lib_deps` shared via `extra_configs`, with comments and `build_flags`
  containing spec-like strings.
- CI now enforces an 80% coverage floor (`--cov-fail-under=80`).
- Argv-level pinning for `restore` tests catches accidental flag drift at
  PR review time.
- Real-world tag fixtures parametrize version-parsing tests over 15 tag
  shapes from production projects.

## [0.1.0] - 2026-04-23

### Added
- Build snapshot for reproducible builds with SOURCE_DATE_EPOCH support
- GitHub-aware update detection for git dependencies and platform URLs
- ConfigSourceTracker for config file origin tracking across extra_configs
- Outdated and update commands with CI report output and coverage
- Dependency scanning: registry (semver ranges and exact), git deps, transitive deps
- Lockfile generation, restore, and drift check commands
- PlatformIO custom target integration (lock-capture, lock-check, lock-restore)
- GitHub Actions integration examples with caching
- Test fixtures: mixed-deps, minimal-native, registry-semver, registry-exact, shadow-copy

### Fixed
- Update command now searches extra_configs files for lib_deps

[Unreleased]: https://github.com/m-mcgowan/pio-lock/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/m-mcgowan/pio-lock/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/m-mcgowan/pio-lock/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/m-mcgowan/pio-lock/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/m-mcgowan/pio-lock/releases/tag/v0.1.0
