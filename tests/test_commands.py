"""Tests for the capture, restore, and check commands."""

from __future__ import annotations

import json

import pytest

import pio_lock
from tests.conftest import espressif32_lock, write_lockfile


class TestCapture:
    """Tests for the capture command."""

    def test_capture_creates_lockfile(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
        fake_pio,
    ):
        make_registry_lib("testenv", "MyLib", "1.0.0", project_dir=tmp_project)
        fake_pio({"testenv": espressif32_lock()})

        rc = pio_lock.capture(tmp_project, ["testenv"])
        assert rc == 0

        lockfile = tmp_project / "pio.lock.json"
        assert lockfile.exists()
        data = json.loads(lockfile.read_text())

        assert data["pio_core_version"] == "6.1.18"
        assert "testenv" in data["envs"]
        libs = data["envs"]["testenv"]["libraries"]
        assert len(libs) == 1
        assert libs[0]["name"] == "MyLib"
        assert data["lockfile_version"] == 2
        assert "global_packages" not in data
        assert "platform_url" not in data
        assert data["envs"]["testenv"]["platform"]["version"] == "6.6.0"
        assert (tmp_project / "pio.lock.ini").exists()

    def test_capture_custom_output(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
        fake_pio,
    ):
        make_registry_lib("testenv", "Lib", project_dir=tmp_project)
        fake_pio({"testenv": espressif32_lock()})

        output = tmp_project / "custom" / "lock.json"
        rc = pio_lock.capture(tmp_project, ["testenv"], output_path=output)
        assert rc == 0
        assert output.exists()
        assert not (tmp_project / "pio.lock.json").exists()
        assert json.loads(output.read_text())["lockfile_version"] == 2

    def test_capture_multiple_envs(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
        fake_pio,
    ):
        make_registry_lib("env1", "LibA", project_dir=tmp_project)
        make_registry_lib("env2", "LibB", project_dir=tmp_project)
        (tmp_project / "platformio.ini").write_text(
            "[env]\nplatform = espressif32\n[env:env1]\n[env:env2]\n"
        )
        fake_pio({"env1": espressif32_lock(), "env2": espressif32_lock("6.5.0")})

        rc = pio_lock.capture(tmp_project, ["env1", "env2"])
        assert rc == 0

        data = json.loads((tmp_project / "pio.lock.json").read_text())
        assert "env1" in data["envs"]
        assert "env2" in data["envs"]
        assert data["envs"]["env2"]["platform"]["version"] == "6.5.0"

    def test_capture_fails_without_platformio_ini(self, tmp_path, mock_git_commands):
        rc = pio_lock.capture(tmp_path, ["testenv"])
        assert rc == 1

    def test_capture_records_git_libs(
        self,
        tmp_project,
        make_git_lib,
        mock_git_commands,
        fake_pio,
    ):
        make_git_lib(
            "testenv",
            "git-dep",
            sha="abc123",
            url="https://github.com/test/dep.git",
            project_dir=tmp_project,
        )
        fake_pio({"testenv": espressif32_lock()})
        rc = pio_lock.capture(tmp_project, ["testenv"])
        assert rc == 0

        data = json.loads((tmp_project / "pio.lock.json").read_text())
        git_lib = data["envs"]["testenv"]["libraries"][0]
        assert git_lib["type"] == "git"
        assert git_lib["sha"] == "abc123"
        assert git_lib["url"] == "https://github.com/test/dep.git"


class TestCheck:
    """Tests for the check command."""

    def test_check_passes_when_matching(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
    ):
        make_registry_lib("testenv", "MyLib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "MyLib",
                        "type": "registry",
                        "version": "1.0.0",
                        "owner": "testowner",
                    },
                ],
            },
        )
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 0

    def test_check_detects_version_drift(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
        capsys,
    ):
        make_registry_lib("testenv", "MyLib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "MyLib",
                        "type": "registry",
                        "version": "2.0.0",
                        "owner": "testowner",
                    },
                ],
            },
        )
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 1
        assert "DRIFT" in capsys.readouterr().out

    def test_check_detects_git_sha_drift(
        self,
        tmp_project,
        make_git_lib,
        mock_git_commands,
        capsys,
    ):
        make_git_lib("testenv", "dep", sha="aaa", url="https://x.git", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "dep", "type": "git", "url": "https://x.git", "sha": "bbb"},
                ],
            },
        )
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 1

    def test_check_skips_local_libs(
        self,
        tmp_project,
        make_local_lib,
        mock_git_commands,
    ):
        make_local_lib("testenv", "Local", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Local", "type": "local", "path": "file://lib/local"},
                ],
            },
        )
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 0

    def test_check_fails_on_missing_lockfile(self, tmp_project, mock_git_commands):
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 1

    def test_check_fails_on_missing_env(
        self,
        tmp_project,
        mock_git_commands,
    ):
        write_lockfile(tmp_project, {"other": []})
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 1

    def test_check_detects_missing_library(
        self,
        tmp_project,
        mock_git_commands,
    ):
        # Lockfile says a lib should exist, but libdeps dir is empty
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Ghost", "type": "registry", "version": "1.0.0", "owner": "nobody"},
                ],
            },
        )
        rc = pio_lock.check(tmp_project, ["testenv"])
        assert rc == 1


class TestRestore:
    """Tests for the restore command."""

    def test_restore_skips_already_installed(
        self,
        tmp_project,
        make_registry_lib,
        mock_git_commands,
    ):
        make_registry_lib("testenv", "MyLib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "MyLib",
                        "type": "registry",
                        "version": "1.0.0",
                        "owner": "testowner",
                    },
                ],
            },
        )
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 0
        # pio pkg install should NOT have been called
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert len(install_calls) == 0

    def test_restore_installs_missing_registry_lib(
        self,
        tmp_project,
        mock_git_commands,
        capsys,
    ):
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "NewLib", "type": "registry", "version": "3.0.0", "owner": "acme"},
                ],
            },
        )
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 0
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert len(install_calls) == 1
        assert "acme/NewLib @ ==3.0.0" in install_calls[0]

    def test_restore_installs_git_lib_by_sha(
        self,
        tmp_project,
        mock_git_commands,
    ):
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "GitDep",
                        "type": "git",
                        "url": "https://github.com/test/dep.git",
                        "sha": "deadbeef",
                    },
                ],
            },
        )
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 0
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert len(install_calls) == 1
        assert "https://github.com/test/dep.git#deadbeef" in install_calls[0]

    def test_restore_skips_local_libs(
        self,
        tmp_project,
        make_local_lib,
        mock_git_commands,
    ):
        make_local_lib("testenv", "Local", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Local", "type": "local", "path": "file://lib/local"},
                ],
            },
        )
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 0
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert len(install_calls) == 0

    def test_restore_fails_on_missing_lockfile(self, tmp_project, mock_git_commands):
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 1

    def test_restore_fails_on_missing_env(self, tmp_project, mock_git_commands):
        write_lockfile(tmp_project, {"other": []})
        rc = pio_lock.restore(tmp_project, ["testenv"])
        assert rc == 1

    def test_restore_does_not_skip_dependencies(
        self,
        tmp_project,
        mock_git_commands,
    ):
        """`pio pkg install` must install transitive deps so a clean env builds.

        Passing --skip-dependencies prevents PIO from resolving transitive
        deps of locked libs, which breaks `lock-restore` on a fresh checkout.
        """
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "NewLib", "type": "registry", "version": "3.0.0", "owner": "acme"},
                ],
            },
        )
        pio_lock.restore(tmp_project, ["testenv"])
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert len(install_calls) == 1
        assert "--skip-dependencies" not in install_calls[0]

    def test_restore_registry_argv_is_pinned(
        self,
        tmp_project,
        mock_git_commands,
    ):
        """The exact argv passed to `pio pkg install` for a registry lib.

        Pinning this catches accidental flag drift (e.g. someone re-adding
        --skip-dependencies, or dropping --no-save) at PR review time.
        """
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "NewLib", "type": "registry", "version": "3.0.0", "owner": "acme"},
                ],
            },
        )
        pio_lock.restore(tmp_project, ["testenv"])
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert install_calls == [
            [
                "pio",
                "pkg",
                "install",
                "-d",
                str(tmp_project),
                "-e",
                "testenv",
                "--library",
                "acme/NewLib @ ==3.0.0",
                "--no-save",
            ]
        ]

    def test_restore_git_argv_is_pinned(
        self,
        tmp_project,
        mock_git_commands,
    ):
        """The exact argv passed to `pio pkg install` for a git lib."""
        libdeps = tmp_project / ".pio" / "libdeps" / "testenv"
        libdeps.mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "GitDep",
                        "type": "git",
                        "url": "https://github.com/test/dep.git",
                        "sha": "deadbeef",
                    },
                ],
            },
        )
        pio_lock.restore(tmp_project, ["testenv"])
        install_calls = [c for c in mock_git_commands if c[:3] == ["pio", "pkg", "install"]]
        assert install_calls == [
            [
                "pio",
                "pkg",
                "install",
                "-d",
                str(tmp_project),
                "-e",
                "testenv",
                "--library",
                "https://github.com/test/dep.git#deadbeef",
                "--no-save",
            ]
        ]
        assert len(install_calls) == 1
        assert "--skip-dependencies" not in install_calls[0]


class TestLibInstallSpec:
    """Tests for _lib_install_spec."""

    def test_registry_with_owner(self):
        spec = pio_lock._lib_install_spec(
            {
                "type": "registry",
                "name": "Foo",
                "version": "1.2.3",
                "owner": "bar",
            }
        )
        assert spec == "bar/Foo @ ==1.2.3"

    def test_registry_without_owner(self):
        spec = pio_lock._lib_install_spec(
            {
                "type": "registry",
                "name": "Foo",
                "version": "1.2.3",
            }
        )
        assert spec == "Foo @ ==1.2.3"

    def test_git(self):
        spec = pio_lock._lib_install_spec(
            {
                "type": "git",
                "url": "https://github.com/x/y.git",
                "sha": "abc123",
            }
        )
        assert spec == "https://github.com/x/y.git#abc123"

    def test_local_returns_none(self):
        assert pio_lock._lib_install_spec({"type": "local"}) is None

    def test_unknown_returns_none(self):
        assert pio_lock._lib_install_spec({"type": "magic"}) is None


class TestCLI:
    """Tests for the main() CLI argument parsing."""

    def test_capture_args(self, tmp_project, make_registry_lib, mock_git_commands, fake_pio):
        make_registry_lib("testenv", "Lib", project_dir=tmp_project)
        fake_pio({"testenv": espressif32_lock()})

        rc = pio_lock.main(
            [
                "-d",
                str(tmp_project),
                "capture",
                "-e",
                "testenv",
            ]
        )
        assert rc == 0
        assert (tmp_project / "pio.lock.json").exists()

    def test_check_args(self, tmp_project, make_registry_lib, mock_git_commands):
        make_registry_lib("testenv", "Lib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Lib", "type": "registry", "version": "1.0.0", "owner": "testowner"},
                ],
            },
        )
        rc = pio_lock.main(
            [
                "-d",
                str(tmp_project),
                "check",
                "-e",
                "testenv",
            ]
        )
        assert rc == 0

    def test_restore_args(self, tmp_project, make_registry_lib, mock_git_commands):
        make_registry_lib("testenv", "Lib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Lib", "type": "registry", "version": "1.0.0", "owner": "testowner"},
                ],
            },
        )
        rc = pio_lock.main(
            [
                "-d",
                str(tmp_project),
                "restore",
                "-e",
                "testenv",
            ]
        )
        assert rc == 0

    @staticmethod
    def _locked_lib(tmp_project, make_registry_lib):
        make_registry_lib("testenv", "Lib", "1.0.0", project_dir=tmp_project)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Lib", "type": "registry", "version": "1.0.0", "owner": "testowner"},
                ],
            },
        )

    def test_project_dir_after_subcommand(
        self, tmp_project, make_registry_lib, mock_git_commands, monkeypatch, tmp_path_factory
    ):
        self._locked_lib(tmp_project, make_registry_lib)
        monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))
        assert pio_lock.main(["check", "-e", "testenv", "-d", str(tmp_project)]) == 0
        assert pio_lock.main(["check", "--project-dir", str(tmp_project), "-e", "testenv"]) == 0

    def test_project_dir_before_subcommand_still_works(
        self, tmp_project, make_registry_lib, mock_git_commands, monkeypatch, tmp_path_factory
    ):
        self._locked_lib(tmp_project, make_registry_lib)
        monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))
        assert pio_lock.main(["-d", str(tmp_project), "check", "-e", "testenv"]) == 0
        # Without -d anywhere the current directory is used (no lockfile there).
        assert pio_lock.main(["check", "-e", "testenv"]) == 1


class TestUpdateCLI:
    """update applies by default; --apply is a deprecated no-op."""

    @staticmethod
    def _run(tmp_project, monkeypatch, *flags):
        calls = []

        def fake_update(project_dir, envs, **kwargs):
            calls.append(kwargs)
            return 0

        monkeypatch.setattr(pio_lock, "update", fake_update)
        rc = pio_lock.main(["-d", str(tmp_project), "update", "-e", "testenv", *flags])
        assert rc == 0
        return calls[0]

    def test_update_apply_flag_is_deprecated_noop(self, tmp_project, monkeypatch, capsys):
        default = self._run(tmp_project, monkeypatch)
        assert "deprecated" not in capsys.readouterr().err
        applied = self._run(tmp_project, monkeypatch, "--apply")
        assert applied == default
        assert applied["dry_run"] is False
        assert (
            "--apply is deprecated: update applies by default (use --dry-run to preview)"
            in capsys.readouterr().err
        )

    def test_update_cli_flags(self, tmp_project, monkeypatch):
        kwargs = self._run(
            tmp_project, monkeypatch, "--dry-run", "--lock-only", "--beyond-range", "--lib", "Foo"
        )
        assert kwargs == {
            "dry_run": True,
            "lib_filter": "Foo",
            "lock_only": True,
            "beyond_range": True,
        }


class TestCaptureGitRefs:
    """capture records the requested ref from the lib_deps spec."""

    @staticmethod
    def _capture_lib(tmp_project, make_git_lib, fake_pio, spec, url="https://github.com/o/x.git"):
        (tmp_project / "platformio.ini").write_text(
            f"[env:testenv]\nplatform = espressif32\nboard = esp32dev\nlib_deps =\n  {spec}\n"
        )
        make_git_lib("testenv", "x", sha="abc123", url=url, project_dir=tmp_project)
        fake_pio({"testenv": espressif32_lock()})
        assert pio_lock.capture(tmp_project, ["testenv"]) == 0
        data = json.loads((tmp_project / "pio.lock.json").read_text())
        return data["envs"]["testenv"]["libraries"][0]

    def test_capture_records_branch_ref_from_spec(self, tmp_project, make_git_lib, fake_pio):
        lib = self._capture_lib(
            tmp_project, make_git_lib, fake_pio, "https://github.com/o/x.git#main"
        )
        assert lib["ref"] == "main"
        assert lib["ref_type"] == "branch"

    def test_capture_records_tag_ref(self, tmp_project, make_git_lib, fake_pio):
        lib = self._capture_lib(
            tmp_project, make_git_lib, fake_pio, "https://github.com/o/x.git#v1.2.0"
        )
        assert lib["ref"] == "v1.2.0"
        assert lib["ref_type"] == "tag"

    def test_capture_ref_none_without_hash(self, tmp_project, make_git_lib, fake_pio):
        lib = self._capture_lib(tmp_project, make_git_lib, fake_pio, "https://github.com/o/x.git")
        assert lib["ref"] is None
        assert lib["ref_type"] == "default"

    def test_capture_ref_none_without_matching_spec(self, tmp_project, make_git_lib, fake_pio):
        lib = self._capture_lib(
            tmp_project, make_git_lib, fake_pio, "https://github.com/o/other.git#main"
        )
        assert lib["ref"] is None
        assert lib["ref_type"] == "default"

    def test_capture_ref_matches_url_variants(self, tmp_project, make_git_lib, fake_pio):
        lib = self._capture_lib(
            tmp_project,
            make_git_lib,
            fake_pio,
            "git+https://github.com/o/x.git#main",
            url="https://github.com/o/x",
        )
        assert lib["ref"] == "main"
        assert lib["ref_type"] == "branch"

    def test_capture_ref_matches_named_spec_and_trailing_slash(
        self, tmp_project, make_git_lib, fake_pio
    ):
        lib = self._capture_lib(
            tmp_project,
            make_git_lib,
            fake_pio,
            "x=git+https://github.com/o/x/#v2.0",
            url="https://github.com/o/x.git",
        )
        assert lib["ref"] == "v2.0"
        assert lib["ref_type"] == "tag"


class TestCaptureFloatingGitNote:
    """capture records what is installed; a branch or bare git spec gets a pointer to update."""

    def _capture(self, tmp_project, make_git_lib, fake_pio, spec, capsys):
        (tmp_project / "platformio.ini").write_text(
            f"[env:testenv]\nplatform = espressif32\nboard = esp32dev\nlib_deps =\n  {spec}\n"
        )
        make_git_lib(
            "testenv",
            "x",
            sha="abc1234",
            url="https://github.com/o/x.git",
            project_dir=tmp_project,
        )
        fake_pio({"testenv": espressif32_lock()})
        assert pio_lock.capture(tmp_project, ["testenv"]) == 0
        return capsys.readouterr().out

    @pytest.mark.parametrize(
        "spec", ["https://github.com/o/x.git", "https://github.com/o/x.git#main"]
    )
    def test_floating_spec_names_outdated_and_update(
        self, tmp_project, make_git_lib, fake_pio, capsys, spec
    ):
        out = self._capture(tmp_project, make_git_lib, fake_pio, spec, capsys)
        assert "x: locked the installed commit abc1234" in out
        assert "pio-lock outdated" in out
        assert "pio-lock update" in out

    @pytest.mark.parametrize(
        "spec", ["https://github.com/o/x.git#v1.2.0", "https://github.com/o/x.git#abc1234"]
    )
    def test_fixed_ref_has_no_note(self, tmp_project, make_git_lib, fake_pio, capsys, spec):
        out = self._capture(tmp_project, make_git_lib, fake_pio, spec, capsys)
        assert "locked the installed commit" not in out

    def test_transitive_git_dependency_has_no_note(
        self, tmp_project, make_git_lib, fake_pio, capsys
    ):
        out = self._capture(
            tmp_project, make_git_lib, fake_pio, "https://github.com/o/other.git", capsys
        )
        assert "locked the installed commit" not in out


_LIB_DEPS_INI = (
    "[env:testenv]\nplatform = espressif32\nboard = esp32dev\n"
    "lib_deps =\n    bblanchon/ArduinoJson @ ^7.0.0\n"
)


class TestCaptureWithoutInstalledLibraries:
    """capture records what is installed; with nothing installed it must not lock 'no libraries'.

    In a fresh clone .pio/libdeps/<env> doesn't exist yet. Capturing then used to write
    "libraries": [] over the committed lock (exit 0, one stderr warning), and check passed
    because the lock and the disk agreed on nothing.
    """

    def _locked(self, project, make_registry_lib, fake_pio):
        (project / "platformio.ini").write_text(_LIB_DEPS_INI)
        make_registry_lib("testenv", "ArduinoJson", "7.0.4", project_dir=project)
        fake_pio({"testenv": espressif32_lock()})
        assert pio_lock.capture(project, ["testenv"]) == 0
        return (project / "pio.lock.json").read_text()

    def test_capture_refuses_when_libdeps_is_missing(
        self, tmp_project, make_registry_lib, fake_pio, capsys
    ):
        before = self._locked(tmp_project, make_registry_lib, fake_pio)
        import shutil

        shutil.rmtree(tmp_project / ".pio" / "libdeps")
        capsys.readouterr()

        assert pio_lock.capture(tmp_project, ["testenv"]) == 1
        assert (tmp_project / "pio.lock.json").read_text() == before
        err = capsys.readouterr().err
        assert "lib_deps" in err and "no libraries are installed" in err
        assert "pio-lock restore" in err

    def test_capture_refuses_when_libdeps_is_empty(
        self, tmp_project, make_registry_lib, fake_pio, capsys
    ):
        before = self._locked(tmp_project, make_registry_lib, fake_pio)
        import shutil

        shutil.rmtree(tmp_project / ".pio" / "libdeps" / "testenv" / "ArduinoJson")
        assert pio_lock.capture(tmp_project, ["testenv"]) == 1
        assert (tmp_project / "pio.lock.json").read_text() == before

    def test_capture_allows_only_local_and_pio_lock_lib_deps(self, tmp_project, fake_pio):
        """symlink:// libraries aren't installed into libdeps, and pio-lock isn't locked."""
        (tmp_project / "platformio.ini").write_text(
            "[env:testenv]\nplatform = espressif32\nboard = esp32dev\n"
            "lib_deps =\n    symlink://../mylib\n"
            "    https://github.com/m-mcgowan/pio-lock.git#v0.4.4\n"
        )
        fake_pio({"testenv": espressif32_lock()})
        assert pio_lock.capture(tmp_project, ["testenv"]) == 0
        data = json.loads((tmp_project / "pio.lock.json").read_text())
        assert data["envs"]["testenv"]["libraries"] == []

    def test_check_fails_when_the_lock_has_no_libraries_but_lib_deps_has(
        self, tmp_project, fake_pio, capsys
    ):
        """A lock written by the old behaviour: check must not report it as matching."""
        (tmp_project / "platformio.ini").write_text(_LIB_DEPS_INI)
        fake_pio({"testenv": espressif32_lock()})
        data = {
            "lockfile_version": 2,
            "pio_core_version": "6.1.18",
            "envs": {"testenv": {"libraries": []}},
        }
        (tmp_project / "pio.lock.json").write_text(json.dumps(data))

        assert pio_lock.check(tmp_project, ["testenv"]) == 1
        out = capsys.readouterr().out
        assert "locks no libraries" in out and "lib_deps" in out


_SHA = "d" * 40


class TestRestoreMatchesLibDeps:
    """PlatformIO treats a git or file:// library as installed only when its recorded URL equals
    the lib_deps entry, ref included. Restore installed git libraries as <url>#<sha>, so a later
    `pio pkg install` (or a build) installed them again and moved restore's copy to
    <name>@src-<hash>; capture then locked both. Restore also skipped file:// lib_deps, so
    capture after restore dropped them.
    """

    def _ini(self, project, *lib_deps):
        lines = "".join(f"    {spec}\n" for spec in lib_deps)
        (project / "platformio.ini").write_text(
            f"[env:testenv]\nplatform = espressif32\nboard = esp32dev\nlib_deps =\n{lines}"
        )

    def _installs(self, log):
        return [c[c.index("--library") + 1] for c in log if c[:3] == ["pio", "pkg", "install"]]

    def test_restore_installs_a_git_library_by_its_lib_deps_spec(
        self, tmp_project, make_git_lib, mock_git_commands
    ):
        spec = "https://github.com/test/dep.git#v1.0"
        self._ini(tmp_project, spec)
        # What PlatformIO checks out for #v1.0; the lock wants another commit (the tag moved).
        checkout = make_git_lib(
            "testenv",
            "dep",
            sha="e" * 40,
            url="https://github.com/test/dep.git",
            project_dir=tmp_project,
        )
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "dep",
                        "type": "git",
                        "url": "https://github.com/test/dep.git",
                        "sha": _SHA,
                        "ref": "v1.0",
                        "ref_type": "tag",
                    }
                ]
            },
        )
        assert pio_lock.restore(tmp_project, ["testenv"]) == 0
        assert self._installs(mock_git_commands) == [spec]
        # ...then the checkout is moved to the locked commit, in place.
        assert ["git", "fetch", "--depth=1", "origin", _SHA] in mock_git_commands
        assert ["git", "reset", "--hard", _SHA] in mock_git_commands
        assert (checkout / ".pio-lock-test-sha").read_text() == _SHA

    def test_restore_leaves_a_checkout_already_at_the_locked_commit(
        self, tmp_project, make_git_lib, mock_git_commands
    ):
        self._ini(tmp_project, "dep=https://github.com/test/dep.git#main")
        make_git_lib(
            "testenv",
            "dep",
            sha=_SHA,
            url="https://github.com/test/dep.git",
            project_dir=tmp_project,
        )
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "dep",
                        "type": "git",
                        "url": "https://github.com/test/dep.git",
                        "sha": _SHA,
                    }
                ]
            },
        )
        assert pio_lock.restore(tmp_project, ["testenv"]) == 0
        assert not any(c[:2] == ["git", "reset"] for c in mock_git_commands)

    def test_restore_fails_when_the_checkout_cant_be_found(
        self, tmp_project, mock_git_commands, capsys
    ):
        self._ini(tmp_project, "https://github.com/test/dep.git#v1.0")
        (tmp_project / ".pio" / "libdeps" / "testenv").mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {
                        "name": "dep",
                        "type": "git",
                        "url": "https://github.com/test/dep.git",
                        "sha": _SHA,
                    }
                ]
            },
        )
        assert pio_lock.restore(tmp_project, ["testenv"]) == 1
        assert "locked commit" in capsys.readouterr().err

    def test_restore_installs_file_lib_deps(self, tmp_project, mock_git_commands):
        self._ini(tmp_project, "file://lib/ble_serial", "file://lib/units", "symlink://../x")
        (tmp_project / ".pio" / "libdeps" / "testenv").mkdir(parents=True)
        write_lockfile(
            tmp_project,
            {
                "testenv": [
                    {"name": "Elert BLE Serial", "type": "local", "path": "file://lib/ble_serial"},
                    {"name": "units", "type": "local", "path": "file://lib/units"},
                ]
            },
        )
        assert pio_lock.restore(tmp_project, ["testenv"]) == 0
        assert self._installs(mock_git_commands) == ["file://lib/ble_serial", "file://lib/units"]


_NIMBLE_LOCK = {
    "name": "NimBLE-Arduino",
    "type": "registry",
    "version": "2.5.2",
    "owner": "h2zero",
    "dir": "NimBLE-Arduino",
}


class TestRestoreReplacesOtherCopies:
    """A library already in libdeps at another version (from a build or `pio pkg install` run
    before restore, which resolves a dependency's range to the newest release) stayed where it
    was: PlatformIO installed the locked version beside it as <name>@<version>, and capture then
    locked both. Restore removes every other copy, so the locked one lands in the locked dir.
    """

    def _restore(self, project):
        (project / "platformio.ini").write_text(
            "[env:testenv]\nplatform = espressif32\nboard = esp32dev\n"
        )
        write_lockfile(project, {"testenv": [dict(_NIMBLE_LOCK)]})
        return pio_lock.restore(project, ["testenv"])

    def _libdeps(self, project):
        return sorted(p.name for p in (project / ".pio" / "libdeps" / "testenv").iterdir())

    def _installs(self, log):
        return [c[c.index("--library") + 1] for c in log if c[:3] == ["pio", "pkg", "install"]]

    def test_a_newer_copy_in_the_locked_dir_is_removed_before_installing(
        self, tmp_project, make_registry_lib, mock_git_commands
    ):
        make_registry_lib("testenv", "NimBLE-Arduino", "2.6.0", "h2zero", project_dir=tmp_project)
        assert self._restore(tmp_project) == 0
        assert self._libdeps(tmp_project) == []
        assert self._installs(mock_git_commands) == ["h2zero/NimBLE-Arduino @ ==2.5.2"]

    def test_a_locked_copy_beside_another_version_is_reinstalled_in_the_locked_dir(
        self, tmp_project, make_registry_lib, mock_git_commands
    ):
        make_registry_lib("testenv", "NimBLE-Arduino", "2.6.0", "h2zero", project_dir=tmp_project)
        make_registry_lib(
            "testenv",
            "NimBLE-Arduino",
            "2.5.2",
            "h2zero",
            project_dir=tmp_project,
            dir_name="NimBLE-Arduino@2.5.2",
        )
        assert self._restore(tmp_project) == 0
        assert self._libdeps(tmp_project) == []
        assert self._installs(mock_git_commands) == ["h2zero/NimBLE-Arduino @ ==2.5.2"]

    def test_a_stray_copy_beside_the_locked_one_is_removed(
        self, tmp_project, make_registry_lib, mock_git_commands
    ):
        make_registry_lib("testenv", "NimBLE-Arduino", "2.5.2", "h2zero", project_dir=tmp_project)
        make_registry_lib(
            "testenv",
            "NimBLE-Arduino",
            "2.6.0",
            "h2zero",
            project_dir=tmp_project,
            dir_name="NimBLE-Arduino@2.6.0",
        )
        assert self._restore(tmp_project) == 0
        assert self._libdeps(tmp_project) == ["NimBLE-Arduino"]
        assert self._installs(mock_git_commands) == []

    def test_other_libraries_are_left_alone(
        self, tmp_project, make_registry_lib, mock_git_commands
    ):
        make_registry_lib("testenv", "NimBLE-Arduino", "2.5.2", "h2zero", project_dir=tmp_project)
        make_registry_lib("testenv", "NuS-NimBLE-Serial", "4.2.1", project_dir=tmp_project)
        assert self._restore(tmp_project) == 0
        assert self._libdeps(tmp_project) == ["NimBLE-Arduino", "NuS-NimBLE-Serial"]

    def test_a_library_locked_twice_keeps_both_copies(
        self, tmp_project, make_registry_lib, mock_git_commands
    ):
        make_registry_lib("testenv", "NimBLE-Arduino", "2.6.0", "h2zero", project_dir=tmp_project)
        make_registry_lib(
            "testenv",
            "NimBLE-Arduino",
            "2.5.2",
            "h2zero",
            project_dir=tmp_project,
            dir_name="NimBLE-Arduino@2.5.2",
        )
        (tmp_project / "platformio.ini").write_text(
            "[env:testenv]\nplatform = espressif32\nboard = esp32dev\n"
        )
        other = dict(_NIMBLE_LOCK, version="2.6.0", dir="NimBLE-Arduino")
        write_lockfile(
            tmp_project, {"testenv": [dict(_NIMBLE_LOCK, dir="NimBLE-Arduino@2.5.2"), other]}
        )
        assert pio_lock.restore(tmp_project, ["testenv"]) == 0
        assert self._libdeps(tmp_project) == ["NimBLE-Arduino", "NimBLE-Arduino@2.5.2"]
        assert self._installs(mock_git_commands) == []
