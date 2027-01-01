# Argvus Session

<div align="center">

[![CI](https://github.com/argvus/argvus-session/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/argvus/argvus-session/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/argvus/argvus-session)](./LICENSE)
[![Language: Shell](https://img.shields.io/badge/Shell-POSIX-4EAA25?logo=gnubash&logoColor=white)](https://www.gnu.org/software/bash/)
[![Platform: Arch Linux | Wayland](https://img.shields.io/badge/platform-Arch%20Linux%20%7C%20Wayland-1793D1?logo=archlinux&logoColor=white)](https://archlinux.org/)
[![Pull requests](https://img.shields.io/github/issues-pr/argvus/argvus-session)](https://github.com/argvus/argvus-session/pulls)
[![Issues](https://img.shields.io/github/issues/argvus/argvus-session)](https://github.com/argvus/argvus-session/issues)
[![Last commit](https://img.shields.io/github/last-commit/argvus/argvus-session)](https://github.com/argvus/argvus-session/commits/main)
[![Docs](https://img.shields.io/badge/docs-project-blue)](./docs/)

</div>

Argvus Session provides the lifecycle and supervision infrastructure for the
Argvus Desktop Environment.

It ships the graphical entrypoints, shared bootstrap helpers, session
controller, and systemd user units that bind ARGVUS
desktop processes to one explicit session target. Component packages own
desktop configuration domains such as shell UI, taskbar, notifications, lock
screen, power, display, network, app profiles and portals. The `argvus` package
coordinates the complete desktop as a metapackage.

The session package depends on `argvus-hyprland` because its launcher requires
the packaged Hyprland configuration. Because the clipboard watcher units live
here, it also depends on `cliphist` and `wl-clipboard`.

## Flow

```text
greetd / display manager / TTY
        |
        v
argvus-session
        |
        |-- prepare ARGVUS/XDG environment
        |-- synchronize systemd and DBus activation environment
        v
argvus start
        |
        |-- verify user Hyprland config or packaged fallback
        |-- apply VM workarounds
        |-- start the socket-waiting session loading overlay
        v
Hyprland
        |
        v
hyprland.start readiness bridge
        |
        |
        v
argvus-session.target
        |
        |-- argvus-session-prepare.service
        |-- argvus-wallpaper.service
        |-- argvus-shell.service (required by each panel surface)
        |-- argvus-taskbar.service
        |-- argvus-widget-telemetry.service (optional)
        |-- argvus-window-bar.service
        |-- argvus-dunst.service
        |-- argvus-hypridle.service
        |-- argvus-polkit.service
        |-- argvus-secret-service.service
        |-- argvus-clipboard-text.service
        |-- argvus-clipboard-image.service
        |-- argvus-keyboard-layout.service
        |-- argvus-autostart.service (runs only the autostart entries the user enabled in ~/.config/autostart)
        `-- argvus-virtualbox-guest.service (VirtualBox guests with virtualbox-guest-utils only)
```

`argvus start` starts `argvus-session-loading.service` before launching
Hyprland. The helper waits for the new Wayland socket without delaying the
compositor, then starts the normal `--spinner-only` GTK layer-shell overlay.
The existing `hyprland.start` readiness bridge stops that unit, so SIGTERM
remains the sole mechanism that removes the spinner after desktop startup.

Hyprland remains launched by `argvus start` instead of being moved under
`systemd --user` directly. This preserves the current greetd/display-manager/TTY
paths, `start-hyprland` compatibility, Lua config verification, VM detection,
user config override, and packaged fallback behavior. The Hyprland Lua
`hyprland.start` event is only a readiness bridge that runs
`argvus sessionctl ready`.

`argvus-widget-telemetry.service` is intentionally opt-in. It is started by the
shell/sysinfo toggle only after the user enables it, and future logins start it
again only while that saved state remains enabled. This avoids a second polling
telemetry surface during login. `argvus-shell.service` hosts the Taskbar,
Telemetry, Floating Window Bar, and Control Panel surfaces in one Quickshell
process. The former `argvus-bars.service` name remains as a compatibility unit
that starts the shared host; surface units depend on `argvus-shell.service`
directly. `argvus-shell.service` also pulls in the Taskbar, Floating Window Bar
and Widget Telemetry units with `Wants=`, so every start of the shell (including
through `argvus-bars.service` or an automatic restart after a failure) starts
them too. Widget Telemetry keeps its own `ExecCondition`, so a disabled panel
stays off.

For an on-demand refresh, `argvus-refresh.service` restarts the window-management
backend, shared Shell host, Taskbar and Widget Telemetry, then runs
`argvus-hyprland.service` to reload the compositor configuration. Restarting the
backend loads updated `argvus` code while preserving its minimized-window registry.
Trigger it with
`systemctl --user restart argvus-refresh.service`. It is not part of the session
target and does not run automatically at login.

When `argvus start` runs, it asks `argvus virtualization environment` whether
the machine is a virtual machine and whether its GPU can draw. A virtual machine
with 3D acceleration uses it, and the session does not force software rendering.
Only when that acceleration is missing does the session export
`LIBGL_ALWAYS_SOFTWARE=1` and `ARGVUS_LOW_POWER=1`. Being inside a virtual
machine does not turn off visual effects by itself. `ARGVUS_VM_RENDERING` accepts
`auto` (the default), `software` or `hardware` and overrides that choice inside a
virtual machine; on physical hardware it has no effect.
`ARGVUS_LOW_POWER=1` makes the wallpaper start `swaybg` before `hyprpaper`. The
interactive visual settings are persisted independently by `argvus config` as
`/effects/animations`, `/effects/blur_global_enabled` and one
`/effects/transparency_<surface>_enabled` switch per surface. The former
`data/state/animations` and `data/state/transparency` files are no longer read
or written.

When Hyprland exits, `argvus start` stops `argvus-session.target`, asks
`graphical-session.target` to stop if active, then exits with Hyprland's exit
status. Services with `PartOf=argvus-session.target graphical-session.target`
are stopped as part of logout so ARGVUS-owned panels, daemons, applets, and
clipboard watchers do not survive the session.

## Commands

```sh
argvus sessionctl start
argvus sessionctl stop
argvus sessionctl restart
argvus sessionctl reload
argvus sessionctl status
argvus sessionctl logs
```

Useful component restarts:

```sh
argvus sessionctl restart taskbar
argvus sessionctl restart wallpaper
argvus sessionctl restart dunst shell
argvus sessionctl restart clipboard keyboard-layout blueman-applet
```

`reload` re-applies mutable ARGVUS state through component-owned one-shot
scripts, reloads Hyprland, reapplies monitor changes, and restarts only the
services that need fresh configuration.

`argvus-blueman-applet.service` is still installed for users who want Blueman's
legacy tray applet, but it is no longer pulled into the default session target.
Bluetooth power/status is surfaced by `argvus bluetooth` commands consumed by the
Quickshell taskbar and the Quickshell control-panel card.

## Environment

`argvus session` and `argvus start` preserve the existing ARGVUS environment:

- `ARGVUS_CONFIG_HOME`
- `ARGVUS_SYSTEM_CONFIG`
- `XDG_CONFIG_HOME`
- `XDG_CONFIG_DIRS`
- `XDG_CURRENT_DESKTOP=Hyprland`
- `XDG_SESSION_DESKTOP=Hyprland`
- `XDG_SESSION_TYPE=wayland`
- `DESKTOP_SESSION=argvus`
- `GDMSESSION=argvus`

`argvus sessionctl import-environment` synchronizes these values, plus Wayland,
Hyprland, Qt, cursor, and DBus variables, into `systemd --user` and DBus
activation with `systemctl --user import-environment` and
`dbus-update-activation-environment --systemd` when available.

## Portals And PolicyKit

XDG portals are not manually killed or restarted by ARGVUS. They remain owned by
their upstream DBus/systemd activation path.

PolicyKit is integrated through `argvus-polkit.service`, which requests the
upstream `hyprpolkitagent.service` when that user unit is installed and stops it
with the ARGVUS session. ARGVUS does not start a second agent instance.

## Secret Service

`argvus-secret-service.service` starts the upstream `gnome-keyring` daemon
(`secrets` component only) when `gnome-keyring` is installed, and stops it with
the session. `argvus sessionctl secret-service-status` reports its state. The
provider is optional and does not change PAM; see the graphical session docs
for unlock behavior and how to mask the unit to use another provider.

## Layout

```text
src/usr/bin/
  argvus-session
  argvus start
  argvus tty
  argvus sessionctl
src/usr/share/argvus/session/
  config/systemd/user/argvus-session.target
  config/wayland-sessions/argvus.desktop
  sh/bootstrap.sh
```

## Installation

```sh
make install
```

Use `DESTDIR` for packaging:

```sh
make DESTDIR="$pkgdir" PREFIX=/usr install
```

The packaged Hyprland configuration is owned by `argvus-hyprland`; the session
launcher consumes it from `/usr/share/argvus/hyprland/config/hyprland.lua`. A stock
Hyprland template containing `AUTOGENERATED HYPRLAND CONFIG` is ignored so it
cannot mask the ARGVUS configuration; customized user files remain supported.
The package
installs user units into `/usr/lib/systemd/user`. Users can override
them with normal systemd drop-ins under `~/.config/systemd/user/<unit>.d/`.
Services are not enabled globally; logging into ARGVUS starts
`argvus-session.target` explicitly.

## Logs

```sh
journalctl --user -u argvus-session.target -u 'argvus-*.service'
journalctl --user -u argvus-shell.service
journalctl --user -u argvus-taskbar.service
```

The bootstrap log remains at:

```text
${XDG_STATE_HOME:-$HOME/.local/state}/argvus/session.log
```

## Release Flow

Tag pushes build the Arch package, upload it with `SHA256SUMS` as a one-day workflow
artifact, and publish the package to the OrbitBits pacman repository through
`orbitbits/packaging`. The package job also creates a GitHub Release for the tag with generated release notes; GitHub attaches only the source archives, and no package file and no `SHA256SUMS` is attached to it. The OrbitBits pacman repository is not live yet, so until it is, the package is not available anywhere else.

## Related Repositories

- https://github.com/argvus/argvus
- https://github.com/argvus/argvus
- https://github.com/argvus/argvus-display

## Contributing and policies

- [CONTRIBUTING.md](https://github.com/argvus/.github/blob/main/CONTRIBUTING.md) — contribution workflow
- [SECURITY.md](https://github.com/argvus/.github/blob/main/SECURITY.md) — private vulnerability reports
- [Code of Conduct](https://github.com/argvus/.github/blob/main/policies/CODE_OF_CONDUCT.md) — community standards
- [AI usage policy](https://github.com/argvus/.github/blob/main/policies/IA_USAGE.md) — rules for AI-assisted contributions
