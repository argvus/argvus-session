#!/usr/bin/env python3
"""Exercise the session reload flow without reaching the live session.

The reload decisions, unit tables and the compositor calls live in
argvus-config and are covered by its Rust tests. These tests check the part
that stays in argvus-sessionctl: which argvus-config command it runs, with
which arguments, and how it reports the result.

Every test isolates the environment: a mock bin directory replaces the
private commands, a mock systemctl and hyprctl record calls, and the
Hyprland and Wayland variables are removed so nothing reaches the real
compositor or the user manager.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ISOLATED_VARIABLES = ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "DISPLAY")

# Mock argvus-config. It records every call, answers the plan from STUB_PLAN,
# and writes the marker for the commands that changed state.
MOCK_CONFIG = """#!/bin/sh
# The post-readiness Welcome hook is deliberately tested through this mock.
if [ "$1" = welcome ]; then
  printf 'argvus welcome %s\\n' "$*" >> "$TEST_LOG"
  exit "${STUB_WELCOME_STATUS:-0}"
fi
# The shell calls `argvus config <command>`; the mock answers the command after `config`.
[ "$1" = config ] && shift
case "$1" in
  session-prepare) printf prepared > "$TEST_MARKER" ;;
  session-reload-config)
    printf reload > "$TEST_MARKER"
    printf 'argvus config %s\\n' "$*" >> "$TEST_LOG"
    exit "${STUB_RELOAD_STATUS:-0}" ;;
  session-plan) printf '%b' "${STUB_PLAN:-plan\\nfull\\n}"; exit 0 ;;
  get) printf '%s\\n' "$STUB_CLIPBOARD_ENABLED"; exit 0 ;;
  session-telemetry) printf 'disabled\\n'; exit 0 ;;
esac
printf 'argvus config %s\\n' "$*" >> "$TEST_LOG"
exit 0
"""


def write_executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


def mock_bin(base):
    """A bin directory with the mocks every test needs."""
    mockbin = base / "bin"
    mockbin.mkdir()
    write_executable(mockbin / "dbus-update-activation-environment", "#!/bin/sh\nexit 0\n")
    write_executable(
        mockbin / "systemctl",
        '#!/bin/sh\n'
        'if [ "$1" = "--user" ] && [ "$2" = "show-environment" ]; then exit 0; fi\n'
        'if [ "${STUB_READY:-0}" = 1 ] && [ "$1" = "--user" ] && [ "$2" = "is-active" ]; then exit 1; fi\n'
        'printf "%s\\n" "$*" >> "$TEST_LOG"\n')
    # A hyprctl that is never the compositor's: it only records the call.
    write_executable(mockbin / "hyprctl", '#!/bin/sh\nprintf "hyprctl %s\\n" "$*" >> "$TEST_LOG"\n')
    write_executable(mockbin / "argvus", MOCK_CONFIG)
    return mockbin


def isolated_env(mockbin, base, **extra):
    """The environment of a sessionctl run, with the session variables removed."""
    env = {key: value for key, value in os.environ.items() if key not in ISOLATED_VARIABLES}
    env |= {
        "PATH": str(mockbin) + os.pathsep + os.environ["PATH"],
        "ARGVUS_COMMANDS_DIR": str(mockbin),
        "ARGVUS_SYSTEM_CONFIG": str(ROOT / "src/usr/share/argvus"),
        "ARGVUS_CONFIG_HOME": str(base / "config"),
        "XDG_CACHE_HOME": str(base / "cache"),
        "XDG_STATE_HOME": str(base / "state"),
        "XDG_RUNTIME_DIR": str(base / "run"),
        "TEST_LOG": str(base / "commands.log"),
    }
    env.update(extra)
    return env


def run_sessionctl(env, *arguments):
    return subprocess.run(
        ["sh", str(ROOT / "src/usr/bin/argvus-sessionctl"), *arguments],
        env=env, capture_output=True, text=True, timeout=10)


def read_log(base):
    log = base / "commands.log"
    return log.read_text().splitlines() if log.exists() else []


class SessionctlDelegationTests(unittest.TestCase):
    def test_session_target_directly_owns_panels_host_lifecycle(self):
        target = Path(__file__).resolve().parents[1] / (
            "src/usr/share/argvus/session/config/systemd/user/argvus-session.target"
        )
        contents = target.read_text()
        self.assertIn("Wants=argvus-shell.service", contents)
        self.assertIn("Wants=argvus-taskbar.service", contents)

    def test_shell_host_starts_the_bar_surfaces_it_hosts(self):
        # The surfaces require the shell, so a stop of the shell stops them;
        # every start of the shell must bring them back.
        units = Path(__file__).resolve().parents[1] / (
            "src/usr/share/argvus/session/config/systemd/user"
        )
        shell_unit = (units / "argvus-shell.service").read_text()
        wanted = [
            line.split("=", 1)[1].split()
            for line in shell_unit.splitlines()
            if line.startswith("Wants=")
        ]
        wanted = {unit for units_line in wanted for unit in units_line}
        for surface in ("taskbar", "window-bar", "widget-telemetry"):
            unit = f"argvus-{surface}.service"
            self.assertIn(unit, wanted)
            contents = (units / unit).read_text()
            self.assertIn("Requires=argvus-shell.service", contents)
            self.assertIn("After=argvus-shell.service", contents)

    def test_shell_host_dispatch_is_not_shadowed_by_legacy_quickshell_alias(self):
        root = Path(__file__).resolve().parents[1]
        units = root / "src/usr/share/argvus/session/config/systemd/user"
        shell_unit = (units / "argvus-shell.service").read_text()
        panels_compat = (units / "argvus-panels.service").read_text()
        sessionctl = (root / "src/usr/bin/argvus-sessionctl").read_text()

        self.assertIn("ExecStart=/usr/bin/argvus sessionctl run shell", shell_unit)
        self.assertIn("start argvus-shell.service", panels_compat)
        self.assertIn("    shell)\n", sessionctl)
        self.assertIn("control-panel|quickshell)", sessionctl)
        self.assertNotIn("control-panel|shell|quickshell)", sessionctl)

    def test_clipboard_preference_controls_both_watchers(self):
        with tempfile.TemporaryDirectory(dir="/tmp/argvus") as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            write_executable(mockbin / "cliphist", "#!/bin/sh\nexit 0\n")
            write_executable(
                mockbin / "wl-paste",
                '#!/bin/sh\nprintf "wl-paste %s\\n" "$*" >> "$TEST_LOG"\n',
            )
            for enabled, action in [("false", "stop"), ("true", "start")]:
                env = isolated_env(mockbin, base, STUB_CLIPBOARD_ENABLED=enabled)
                result = run_sessionctl(env, "sync-clipboard")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(
                    f"--user {action} argvus-clipboard-text.service argvus-clipboard-image.service",
                    read_log(base),
                )
                for kind in ["text", "image"]:
                    result = run_sessionctl(env, "run", f"clipboard-{kind}")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    command = f"wl-paste --type {kind} --watch cliphist store"
                    self.assertEqual(command in read_log(base), enabled == "true")

    def test_ready_attempts_welcome_only_after_the_desktop_readiness_wait(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base, STUB_READY="1")
            result = run_sessionctl(env, "ready")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("--user start argvus-session.target", calls)
            self.assertIn("--user stop argvus-session-loading.service", calls)
            self.assertIn("argvus welcome welcome --if-needed", calls)

    def test_prepare_runs_the_session_preparation_in_argvus_config(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            marker = base / "prepared"
            env = isolated_env(mockbin, base, TEST_MARKER=str(marker))
            result = run_sessionctl(env, "prepare")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(marker.read_text(), "prepared")
            self.assertNotIn("start --wait argvus-config.service", "\n".join(read_log(base)))

    def test_reload_delegates_to_config_service_without_nested_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            marker = base / "reloaded"
            env = isolated_env(mockbin, base, ARGVUS_THEME_SWITCH="1", TEST_MARKER=str(marker))
            result = run_sessionctl(env, "reload")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--user reload-or-restart argvus-config.service",
                          "\n".join(read_log(base)))
            self.assertFalse(marker.exists(), "the projection must not run from the reload")

    def test_reload_desktop_runs_the_runtime_reload_only(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            marker = base / "reloaded"
            env = isolated_env(mockbin, base, TEST_MARKER=str(marker))
            result = run_sessionctl(env, "reload-desktop")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(marker.read_text(), "reload")
            self.assertIn("argvus config session-reload-config", read_log(base))
            self.assertNotIn("--user restart argvus-shell.service", read_log(base))

    def test_login_reload_delegates_without_reimporting_the_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            marker = base / "reloaded"
            env = isolated_env(mockbin, base, TEST_MARKER=str(marker))
            result = run_sessionctl(env, "reload-desktop", "--login")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("argvus config session-reload-config --login", calls)
            # Session preparation imported the environment just before.
            self.assertFalse(any("import-environment" in call for call in calls), calls)

    def test_full_reload_restarts_components_only_after_a_successful_reload(self):
        for status in (0, 42, None):
            with self.subTest(reload_status=status), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                mockbin = mock_bin(base)
                marker = base / "reloaded"
                # 127 is what a missing command returns; it is the failure case.
                reload_status = 127 if status is None else status
                env = isolated_env(mockbin, base, TEST_MARKER=str(marker),
                                   STUB_RELOAD_STATUS=str(reload_status),
                                   STUB_PLAN="plan\\nfull\\n")
                result = run_sessionctl(env, "apply-config-runtime")
                expected = reload_status
                self.assertEqual(result.returncode, expected, result.stderr)
                calls = read_log(base)
                restarts = [line for line in calls if line.startswith("argvus config session-restart")]
                if status == 0:
                    self.assertEqual(restarts, [
                        "argvus config session-restart wallpaper hypridle taskbar dunst "
                        "control-panel polkit"])
                else:
                    self.assertEqual(restarts, [])
                # The full plan recreates the bars and the panel: under the splash.
                self.assertIn("argvus config session-splash start", calls)

    def test_targeted_power_reload_restarts_only_hypridle(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base, STUB_PLAN="targets\\nhypridle\\n")
            result = run_sessionctl(env, "apply-config-runtime")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("argvus config session-restart hypridle", calls)
            self.assertEqual([line for line in calls if " restart " in line
                              and line.startswith("--user")], [])

    def test_in_place_reloads_show_no_splash(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base,
                               STUB_PLAN="targets\\nhyprland\\nconsumers\\nwallpaper\\npolkit\\n")
            result = run_sessionctl(env, "apply-config-runtime")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertNotIn("argvus config session-splash start", calls)
            self.assertIn("argvus config theme-runtime consumers", calls)
            self.assertIn("argvus config theme-runtime wallpaper", calls)
            self.assertIn("argvus config session-restart polkit", calls)
            self.assertFalse(any(line.startswith("argvus config session-restart")
                                 and ("taskbar" in line or "taskbar" in line)
                                 for line in calls), calls)

    def test_recreating_the_taskbar_shows_the_splash(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base, STUB_PLAN="targets\\nhyprland\\ntaskbar\\n")
            result = run_sessionctl(env, "apply-config-runtime")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("argvus config session-splash start", calls)
            self.assertIn("argvus config session-restart taskbar", calls)
            self.assertLess(calls.index("argvus config session-splash start"),
                            calls.index("argvus config session-restart taskbar"))

    def test_mode_switch_forces_taskbar_telemetry_and_hyprland_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base, STUB_PLAN="plan\\nnone\\n",
                               ARGVUS_MODE_SWITCH="1")
            result = run_sessionctl(env, "apply-config-runtime")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("argvus config session-reload-config", calls)
            self.assertIn("argvus config session-restart taskbar widget-telemetry", calls)
            self.assertFalse(any("session-restart wallpaper" in call or
                                 "session-restart control-panel" in call
                                 for call in calls), calls)

    def test_selector_keeps_progress_without_session_splash(self):
        for plan in ("plan\\nfull\\n", "targets\\ntaskbar\\nwidget_telemetry\\n"):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                env = isolated_env(mock_bin(base), base, STUB_PLAN=plan,
                                   ARGVUS_SELECTOR_APPLY="1")
                result = run_sessionctl(env, "apply-config-runtime")
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = read_log(base)
                self.assertFalse(any("session-splash" in call for call in calls), calls)
                self.assertEqual(sum("session-restart" in call for call in calls), 1)

    def test_custom_theme_forces_all_required_surface_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            env = isolated_env(mockbin, base, STUB_PLAN="plan\\nnone\\n",
                               ARGVUS_CUSTOM_THEME="1", ARGVUS_THEME_APPLYING="1")
            result = run_sessionctl(env, "apply-config-runtime")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("argvus config session-reload-config", calls)
            self.assertIn("argvus config theme-runtime consumers", calls)
            self.assertIn("argvus config session-restart wallpaper", calls)
            self.assertIn("argvus config session-restart taskbar control-panel", calls)

    def test_import_publishes_user_default_and_clears_inherited_language(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            mockbin = mock_bin(base)
            write_executable(mockbin / "locale", '#!/bin/sh\nprintf "en_US.utf8\\n"\n')
            write_executable(mockbin / "systemctl", '#!/bin/sh\n'
                             'if [ "$2" = show-environment ]; then exit 0; fi\n'
                             'printf "manager:%s|%s|%s|%s\\n" "$LANG" "$LC_ALL" "$LC_MESSAGES" "$LANGUAGE" >> "$TEST_LOG"\n'
                             'printf "%s\\n" "$*" >> "$TEST_LOG"\n')
            write_executable(mockbin / "dbus-update-activation-environment", '#!/bin/sh\n'
                             'printf "dbus:%s|%s|%s|%s\\n" "$LANG" "$LC_ALL" "$LC_MESSAGES" "$LANGUAGE" >> "$TEST_LOG"\n'
                             'printf "%s\\n" "$*" >> "$TEST_LOG"\n')
            env = isolated_env(mockbin, base, LANG="pt_BR.UTF-8", LC_ALL="C.UTF-8",
                               LC_MESSAGES="pt_BR.UTF-8", LANGUAGE="pt_BR")
            result = run_sessionctl(env, "import-environment")
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = read_log(base)
            self.assertIn("manager:en_US.UTF-8||en_US.UTF-8|en_US", calls)
            self.assertIn("dbus:en_US.UTF-8||en_US.UTF-8|en_US", calls)
            self.assertTrue(any("LANGUAGE" in call and "LC_ALL" in call for call in calls))
            self.assertFalse((base / "config/locale.conf").exists())


if __name__ == "__main__":
    unittest.main()
