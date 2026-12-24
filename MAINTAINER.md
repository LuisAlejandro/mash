# Maintainer Guide

Quick reminders for Mash. The workflow skills come from one pinned checkout,
`mash-programming-skills`, and are staged into the app at
`Contents/Resources/defaults/pi/skills` — they are not in this repo. Fleet
setup lives in **maintainer-tools**.

## Feature work

`mash-brainstorm` → `mash-plan` → `mash-work` → `mash-qa` → `mash-pr`. Repeat
until ready to ship. `mash-lint` runs lint/format/type-check scoped to the
session's changed files.

## Version

`VERSION` at the repo root is the **only** place the app version lives.
`packaging/build.sh` reads it into the bundle's `CFBundleShortVersionString` and
`CFBundleVersion`. `bumpversion` is its only writer — never edit it by hand, or
`.bumpversion.cfg` and `VERSION` will disagree and the release gate will fail.

## Release

From a **clean** `develop`:

| Step | Command / skill |
|------|-----------------|
| Translations | `python3 scripts/translate.py` (**before** the gate) |
| Interactive | `mash-release` (default **patch**; `minor` / `major` when needed) |
| Manual | `make release-preflight` then `make release-patch` (or `-minor` / `-major`) |
| Rollback | `VERSION=<version> make undo-release` |

`make release-preflight` runs `scripts/release-preflight.sh`, which proves the
release on this Mac before anything is tagged, in this order:

1. **Consistency** — `scripts/preflight.sh`: every shipped script parses,
   `VERSION`/.bumpversion.cfg/the tag agree, the manifest and catalogs are valid,
   the release inputs exist. This offline script is also the CI gate at the tag.
2. **Lint and format** — `rustfmt --check` and clippy's correctness group on the
   four Rust crates Mash owns, and ruff's error rules on Mash's Python. Held to
   the clean baseline: the style backlogs (clippy ~90, ruff ~150) are not gated.
3. **Tests** — `make test`, every suite.
4. **Build** — `packaging/build.sh`, the real macOS app from the pinned upstreams
   and Mash's patches, ad-hoc signed, then checked for its version and
   `codesign --verify --deep --strict`. Log: `dist/release-preflight-build.log`.

Expect about half an hour, most of it the build. It needs the network (the build
fetches every pin), Xcode with the Metal toolchain, the Ghostty fork checkout and
Zig 0.16.0 where `build.sh` looks for them, plus `ruff`. It needs no Docker and no
Developer ID: signing and notarization stay in the release CI.

`make release-*` runs this gate before creating the release branch or bumping
anything, and refuses `MASH_PREFLIGHT_SKIP_BUILD=1`, so a tree that does not
build stops the release instead of producing a tag only the artifact build
rejects. Every failure of the first 0.5.2 attempts was in step 4.

### Translations

Every user-facing string Mash owns lives in `packaging/i18n/messages/<component>/`,
one JSON catalog per language. English is the source of truth; the other 14 are
generated, never written by hand:

```bash
python3 scripts/translate.py --dry-run   # list missing, stale or mismatched keys
python3 scripts/translate.py             # translate them with the configured Pi model
```

**Order: translate, then `make release-preflight`.** The gate
(`packaging/tests/test_i18n_catalog.py --check`) fails on a missing key, a stale
entry (its English text changed after it was translated), a translation-only key,
an empty value or a changed `{placeholder}`, so a release with incomplete
catalogs never gets past preflight. `scripts/translate.py` imports that same
check, so it repairs exactly what the gate would reject; it never edits
`en.json`, and a rejected reply (malformed JSON, wrong keys, dropped
placeholder) leaves every catalog byte-identical.

Completeness is the gate, not review: translations ship unreviewed by design.

**Linux integration before release.** Run Actions → Artifacts on the candidate branch with the tag field **empty**. This builds real Ubuntu payloads, then tests Fedora 45 (amd64 and arm64) and Arch (amd64). It does not publish releases, attestations, APT indices or AUR recipes. Inspect all three package jobs and complete the desktop checklist before enabling the repository variable `MASH_EXTENDED_LINUX=true`. Leave it unset to keep the Fedora and Arch jobs out of tagged releases.

A tagged run publishes the macOS DMG, both Ubuntu packages and payload archives with checksums. With extended Linux enabled, both RPMs and the Arch recipe archive must pass before publication. Only the Debian packages go to APT. The AUR upload runs after the release becomes public; missing credentials produce a warning and a job summary. The downloadable recipe remains available regardless of AUR status.

Publishing a release by hand in the GitHub UI builds nothing: the build is
dispatched by `scripts/release.sh`, not by the publish event.

## Before `make release-*`

- Tools: `git`, git-flow, `make`, `gh`, `bumpversion`, and a GPG signing key
  (`git config user.signingkey` — the bump commit is signed).
  Docker is **not** required: there is no `docker-compose.yml` here.
- Clean working tree. Both `scripts/release.sh` and `bumpversion` refuse to run
  otherwise.
- Post-bump hooks: `.bumpversion.cfg` → `[maintainer-tools]`. Mash has none —
  nothing else embeds the version.

## CI

| Workflow | Trigger | Does |
|---|---|---|
| `push.yml` | push to `develop`, `master`, `release/**` | Runs `scripts/preflight.sh`, then the helper and packaging tests. `release.sh` waits on this run for the release branch before merging. |
| `release.yml` | release published | Runs `scripts/preflight.sh <tag>` at that tag, then dispatches `artifacts.yml`. |
| `artifacts.yml` | manual without tag, or dispatched by `release.yml` with tag | Tests Linux integration or builds and publishes the tagged release as described above. |
| `release.yml` | `workflow_dispatch` | Re-runs the gate at the tag, then dispatches `artifacts.yml`. |
| `keepalive.yml` | schedule | Keeps the repo's scheduled workflows alive. |

`push.yml` gates every push to a long-lived branch, including the `release/<version>`
branch `release.sh` publishes. It is the wait target (`RELEASE_CI_WORKFLOW`
defaults to its filename), so renaming or removing it makes `release.sh` poll for
45 minutes and then fail. `pr.yml` checks pull requests into `develop` with the same
preflight gate and the same macOS and Linux test matrix. The ruleset requires a check
named `Tests`, which an aggregate job reports only when every platform passed.

Winston PR maintenance approves eligible pull requests, repairs failing **Pull Request** checks, and arms GitHub auto-merge. The operator runbook is **maintainer-tools** `docs/winston-pr-maintenance.md`. `mash-qa`, `mash-lint`, and `mash-pr` do not merge or fix CI.

### Required secrets

| Secret | Used for |
|---|---|
| `MACOS_CERT_P12` | base64 of the Developer ID Application `.p12`, imported into a throwaway keychain |
| `MACOS_CERT_PASSWORD` | its password |
| `MASH_KEYCHAIN_PASSWORD` | any value; guards that throwaway keychain |
| `APPLE_ID` | notarization |
| `APPLE_APP_SPECIFIC_PASSWORD` | notarization |
| `APPLE_TEAM_ID` | notarization, and the signing identity name |
| `MASH_APT_DEPLOY_KEY` | private key of the `letsmash-repo` account, for APT publication |
| `AUR_SSH_KEY` | optional: private key of the AUR account that maintains `letsmash-bin`; without it `publish-aur` skips |

Variables, set on the repository:

| Variable | Value |
|---|---|
| `MASH_APT_HOST` | `apt.letsma.sh` (the default when unset) |
| `MASH_APT_USER` | `letsmash-repo` (the default when unset) |
| `MASH_APT_KNOWN_HOSTS` | `apt.letsma.sh ssh-ed25519 <pinned-public-host-key>` |
| `AUR_KNOWN_HOSTS` | `aur.archlinux.org ssh-ed25519 <pinned-public-host-key>`, required once `AUR_SSH_KEY` is set |

No secret is needed to read `mash-programming-skills`: that repo is public, so
CI clones it anonymously. It was made public only after its history was
rewritten to purge a leaked credential — see the pin in `artifacts.yml`.

Nothing here is checked in. This repo is public: keep credentials in these
secrets and in the gitignored `.env` for local runs, never in a tracked file.

### What the build pulls in

`packaging/assets.json` pins all of it, so a release is reproducible: the
Ghostty fork at a fixed commit, the skills checkout pinned to a release tag
(`mash-programming-skills`, required by the build), and the Metal Toolchain
(downloaded per run, ~840 MB). Zig `0.16.0` is the one pin still written in
`artifacts.yml`, because it is a build-time tool rather than a manifest
component.

The skills repo cuts releases and tags them, so the pin is a tag (`ref`)
rather than a commit SHA: a tag names a released, tested
state; a commit only names where a branch happened to be. Bumping the pin means
cutting a release there first, then updating `packaging/assets.json` and
regenerating `packaging/pins.txt` with `python3 packaging/assets.py pins`. The
workflow reads `repo`, `ref`, `commit` and `version` from the manifest through
`python3 packaging/assets.py export`, so there is no second copy to move —
`packaging/tests/test_assets.py` fails if one is ever restated in the workflow.

## Building the Linux package

On Ubuntu 24.04, natively:

```
make package-linux          # or ./packaging/build-linux.sh
make verify-linux PACKAGE=dist/letsmash_0.1.0_amd64.deb
```

Needs the distro's GTK4/libadwaita development packages, `dpkg-dev`, `patchelf`,
`meson`/`ninja`, Zig 0.16.0, blueprint-compiler **0.16.x** (Ubuntu ships 0.12,
which Ghostty rejects; 0.20+ rejects Ghostty's `.blp` files), a Rust toolchain
and Go. The script fetches and checksum-verifies the pinned toolchains itself.

`dist/.cache` (or `MASH_BUILD_CACHE`) holds downloads, toolchains, Zig's and
cargo's caches. A cold build takes about fifteen minutes; a payload-only rebuild
about four. `MASH_SKIP_GHOSTTY=1` reuses the previously built terminal frontend.

The same run writes `dist/letsmash-<version>-linux-<arch>.tar.gz`: the tree the
`.deb` installs, without Debian metadata or the APT keyring. Fedora and Arch
repackage that payload rather than rebuilding it:

```
# On Fedora of the same architecture, with rpm-build:
make package-rpm PAYLOAD=dist/letsmash-0.1.0-linux-amd64.tar.gz
# Anywhere, then build and test on Arch (x86_64 only):
make package-aur PAYLOAD=dist/letsmash-0.1.0-linux-amd64.tar.gz
cd dist/aur && cp ../letsmash-0.1.0-linux-amd64.tar.gz . && makepkg -sf && makepkg --printsrcinfo >.SRCINFO
```

Pass `PACKAGE=path` to `make verify-linux` or `make session-smoke` (legacy `DEB` still works). Install dependencies on the target distribution, including Python 3 and binutils for the ELF audit. The CI lifecycle test uses two packaging revisions of the same real payload; also test a previous public release when available. Fedora checks published GitHub RPM assets, Arch checks the AUR RPC, and Ubuntu continues to read the APT cache.

Ghostty's GTK frontend is built directly from the pinned fork. The fork owns
GTK branding and the full-window terminal layout; the package applies no
Ghostty source patches.

## The APT repository

Ubuntu ships two ways: the `.deb` attached to the release, for a first
install, and a signed APT repository at **`https://apt.letsma.sh/`**, which the
package itself configures so later releases arrive through the ordinary system
update. `artifacts.yml` publishes to it (`publish-apt`) after all assets are
attached and verifies the index before making the release public; a maintainer
does the same thing by hand with
`make publish-apt VERSION=<version>`.

The repository is a **separate reprepro instance** on the same host as
`apt.dockershelf.com`. Its own root, signing key, nginx site, deploy user and
import binary. Nothing in the Mash release path touches `/var/www/debian`, the
`dockershelf-apt` site, the Dockershelf key or `dockershelf-import-incoming`.
Setup, layout and the forked import script are documented in
`packaging/apt/README.md`.

Two things to know before changing it:

- **The suite is `noble`, not `stable`.** `packaging/build-linux.sh` derives
  `Depends` with `dpkg-shlibdeps` from the build machine's libraries, so a
  package built on a later Ubuntu is a different artifact and gets its own
  suite rather than mutating this one.
- **The signing key never enters this repo.** It lives in
  `/var/www/letsmash/.gnupg` on the host. The package ships only its public
  half, at `packaging/linux/letsmash-archive-keyring.gpg`. Losing the private
  key means every installed machine stops trusting the repository: back it up
  out of band, and update the shipped public key if the key is ever replaced.

## Building the DMG by hand

The DMG pipeline runs in CI as above. `packaging/release.sh` can also be run by
hand on a maintainer machine with Xcode, the Metal toolchain, the Ghostty fork,
Zig and Apple credentials in `.env`. `packaging/build.sh` assembles `dist/Mash.app`
alone, without signing or notarizing.

Before tagging, test that DMG on a real Mac with
`packaging/tests/macos-release-checklist.md`.

A macOS release that changes the updater also needs the self-update sign-off in
`packaging/tests/linux-release-checklist.md`, run in a disposable account with a
real notarized pair. Automated suites cover ownership, shutdown, launch gating
and readiness against fixtures; they cannot prove Gatekeeper, real process exit,
or About Mash. Publishing requires evidence that the target build actually runs
afterwards, and that the 0.2.1/0.2.2 transition was exercised — those releases
run their own updater code, so any residual risk there needs release notes and a
supported manual reinstall rather than a claim that shipping alone fixes it.

## One-time GitHub setup

- `master` — the git-flow production branch; `release.sh` finishes each release
  onto it. Restrict pushes to it and to tags.
- Secret scanning and push protection are worth enabling: this repo is public
  and the build consumes Apple credentials.
