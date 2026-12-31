# Development

Argvus Session ships the startup scripts and Wayland session entry used by the
Argvus desktop.

## Repository layout

The repository layout:

```text
packaging/arch/
  remote/PKGBUILD       # tagged release source
  local/PKGBUILD    # local archive source
  common/            # shared source normalization and payload functions
src/usr/             # installed package payload
tools/sh/            # validation and local build scripts
```

## Requirements

This repository is shell-script and desktop-entry based. Local validation
requires `make` and POSIX shell tooling.

On Arch Linux, the package recipe lives at `packaging/arch/PKGBUILD`.

## Commands

Validate the expected files:

```sh
test -f src/usr/share/argvus/session/config/wayland-sessions/argvus.desktop
grep -q '^Exec=/usr/bin/argvus session$' src/usr/share/argvus/session/config/wayland-sessions/argvus.desktop
grep -q '^TryExec=/usr/bin/argvus$' src/usr/share/argvus/session/config/wayland-sessions/argvus.desktop
test -x src/usr/bin/argvus-session
test -x src/usr/bin/argvus-start
test -x src/usr/bin/argvus-tty
sh -n src/usr/bin/argvus-session src/usr/bin/argvus-start src/usr/bin/argvus-tty
```

Validate installation into a staging directory:

```sh
make build
```

## Package Contents

The Arch package installs:

```text
argvus session
argvus start
argvus tty
/usr/share/wayland-sessions/argvus.desktop
/usr/share/licenses/argvus-session/LICENSE
```

The package is architecture-independent, so `makepkg` produces a file named
`argvus-session-X.Y.Z-1-any.pkg.tar.zst`. The release publishes it to the OrbitBits
pacman repository (`https://packages.orbitbits.com/arch/$arch`) through `orbitbits/packaging`.

## Release Flow

1. Tag `vX.Y.Z` and push the tag.
2. Confirm the `package` job builds `argvus-session-X.Y.Z-1-any.pkg.tar.zst`, lints it with namcap, and uploads the package and `SHA256SUMS` as a workflow artifact. The package job also creates a GitHub Release for the tag with generated release notes; GitHub attaches only the source archives, and no package file and no `SHA256SUMS` is attached to it.
3. Confirm the `publish` job sends the publish request to `orbitbits/packaging`, which publishes the package to the OrbitBits pacman repository.

The workflow artifact is kept for one day and is discarded after that; it is only a transport to `orbitbits/packaging`. Published repository files are
immutable, so a rebuild with different content needs a higher `pkgrel`.

Hypridle startup reads the saved `/power/keep_awake` request before consulting
compatibility markers. This also covers session reload after an interrupted
operation with a stale marker. A saved false value allows Hypridle to start.

## GitLab CI

`.gitlab-ci.yml` includes `ci/gitlab/arch-package.yml` from the GitLab project `orbitbits/packaging` (branch `main`). It sets only the inputs that differ from the defaults, such as `pkgbuild_dir` and `validate_command`.

- Merge request: `validate` runs `validate_command` as an unprivileged user, and `spellcheck` runs cspell on the changed files.
- Push to the default branch: the same two jobs are manual, to save GitLab compute minutes.
- Tag `v*`: `package` runs `make validate`, builds the Arch package, writes `SHA256SUMS` and keeps the artifact for one day. `release` creates the GitLab release. `publish` asks `orbitbits/packaging` to publish the package.

If the PKGBUILD names ARGVUS sources as GitHub archives, `package` creates them from the GitLab clones with `git archive`, so the PKGBUILD does not change. No secret is needed: `publish` uses `CI_JOB_TOKEN`.

GitLab and GitHub are independent. Push a tag to each platform to release there. Each platform builds its own copy, so the files of one version can differ. Configure only one of the two repositories as a package source.
