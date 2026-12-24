"""Contract tests for the Linux packaging templates.

These run anywhere, including macOS, because they check the files a package is
built from rather than a built package. Auditing an actual .deb is
packaging/tests/verify-linux-installed.sh's job; this is the part that can fail
fast on a laptop before any Linux build runs.

Run with: python3 packaging/tests/test_linux_package.py
"""

import re
import subprocess
import unittest
from pathlib import Path

PACKAGING = Path(__file__).resolve().parents[1]
LINUX = PACKAGING / "linux"
BUILD = PACKAGING / "build-linux.sh"

# The package name and app id are decisions the rest of the tooling depends on,
# so they are asserted here rather than trusted to stay put.
PACKAGE_NAME = "letsmash"
APP_ID = "app.mash.Mash"


class ControlTemplateTest(unittest.TestCase):
    def setUp(self):
        self.text = (LINUX / "control.in").read_text()

    def test_package_name_avoids_ubuntus_mash_package(self):
        self.assertIn(f"Package: {PACKAGE_NAME}\n", self.text)
        self.assertNotIn("\nPackage: mash\n", self.text)

    def test_required_debian_fields_are_templated(self):
        # Depends is composed from the derived shared-library list plus the
        # runtime commands the launcher invokes, so it may hold several tokens.
        for field in ("Version", "Architecture", "Maintainer", "Installed-Size"):
            with self.subTest(field=field):
                self.assertRegex(self.text, rf"(?m)^{field}: @[A-Z_]+@$")
        self.assertRegex(self.text, r"(?m)^Depends: @[A-Z_]+@(, @[A-Z_]+@)*$")

    def test_runtime_dependencies_cover_unlinked_commands(self):
        # The launcher seeds with rsync and the desktop entry opens files with
        # xdg-open; neither is linked, so both must be declared.
        build = BUILD.read_text()
        self.assertIn("rsync", build)
        self.assertIn("xdg-utils", build)
        # Pi copies selected text on Wayland through wl-copy.
        self.assertIn("wl-clipboard", build)
        # The package-installed APT source is HTTPS; without CA roots apt
        # cannot verify apt.letsma.sh and silently ignores the repository.
        self.assertIn("ca-certificates", build)

    def test_description_names_the_data_folder_contract(self):
        # The single sentence a user reads before installing should say that
        # their configuration survives, because that is the promise the
        # upgrade and removal requirements make.
        self.assertIn("~/.mash", self.text)


class DesktopEntryTest(unittest.TestCase):
    def setUp(self):
        self.text = (LINUX / "app.desktop.in").read_text()

    def test_entry_is_named_for_our_app_id_not_ghostty(self):
        self.assertIn("Icon=@APPID@", self.text)
        self.assertIn("StartupWMClass=@APPID@", self.text)
        self.assertNotIn("com.mitchellh.ghostty", self.text)

    def test_visible_name_is_mash(self):
        self.assertRegex(self.text, r"(?m)^Name=Mash$")

    def test_launch_goes_through_the_private_launcher(self):
        self.assertRegex(self.text, r"(?m)^Exec=/opt/letsmash/bin/letsmash-launch")

    def test_dbus_activation_is_disabled(self):
        # A DBus-activated launch would not inherit Mash's isolated environment.
        self.assertRegex(self.text, r"(?m)^DBusActivatable=false$")

    def test_entry_declares_the_desktop_entry_spec_key(self):
        self.assertRegex(self.text, r"(?m)^\[Desktop Entry\]$")
        self.assertRegex(self.text, r"(?m)^Type=Application$")


class BuildScriptContractTest(unittest.TestCase):
    def setUp(self):
        self.text = BUILD.read_text()

    def test_build_is_pinned_to_the_supported_targets(self):
        self.assertIn("linux-amd64", self.text)
        self.assertIn("linux-arm64", self.text)
        self.assertIn("only; this is", self.text)

    def test_linux_build_avoids_runner_specific_instructions(self):
        self.assertIn('"$zig" build -Dcpu=baseline', self.text)

    def test_ghostty_is_built_without_system_layer_shell(self):
        # Ubuntu 24.04 does not package gtk4-layer-shell, so Ghostty must build
        # its own copy; dropping this flag breaks the build on the baseline.
        self.assertIn("-fno-sys=gtk4-layer-shell", self.text)

    def test_gtk_branding_and_layout_come_from_the_pinned_fork(self):
        self.assertIn('cd "$ghostty_src"', self.text)
        self.assertNotIn("ghostty-gtk-branding.patch", self.text)
        self.assertNotIn("ghostty-gtk-window-layout.patch", self.text)
        guard = (PACKAGING / "carry.sh").read_text()
        self.assertIn('pub const base_application_id = "app.mash.Mash"', guard)
        self.assertIn('pub const resource_path = "/app/mash/Mash"', guard)
        self.assertIn("grep -A1 -F '      [top]'", guard)

    def test_rpath_is_rewritten_before_packaging(self):
        # zig installs lib/libgtk4-layer-shell.so but leaves the binary looking
        # in .zig-cache, so an installed tree cannot start without this.
        self.assertIn("patchelf --set-rpath '$ORIGIN/../lib'", self.text)

    def test_upstream_ghostty_identity_is_removed(self):
        for entry in (
            "com.mitchellh.ghostty.desktop",
            "com.mitchellh.ghostty.service",
            "com.mitchellh.ghostty.metainfo.xml",
        ):
            with self.subTest(entry=entry):
                self.assertIn(entry, self.text)

    def test_package_is_built_reproducibly(self):
        self.assertIn("SOURCE_DATE_EPOCH", self.text)
        self.assertIn("--root-owner-group", self.text)

    def test_no_public_command_is_installed(self):
        # /usr/bin/mash belongs to Ubuntu's bioinformatics package, so nothing
        # is staged there. The script may mention that path in a comment; what
        # matters is that it never writes into it.
        self.assertNotIn("$stage/usr/bin", self.text)
        self.assertNotIn('mkdir -p "$stage/usr/bin"', self.text)


class FreshPatchParityTest(unittest.TestCase):
    def test_daemon_lifetime_is_owned_by_upstream(self):
        carry = (PACKAGING / "carry.sh").read_text()
        library = (PACKAGING / "lib.sh").read_text()
        self.assertNotIn("fresh-daemon-idle-timeout", carry)
        self.assertNotIn("FRESH_DAEMON_IDLE_TIMEOUT", library)
        self.assertFalse((PACKAGING / "patches/fresh-daemon-idle-timeout.patch").exists())

    def test_directory_entry_is_an_explicit_launcher_opt_in(self):
        patch = (PACKAGING / "patches/fresh-daemon-explorer.patch").read_text()
        self.assertIn('var("MASH_FRESH_DIRECTORY_ENTRY")', patch)
        self.assertIn("ExplorerOnEntry::Directory", patch)
        self.assertIn("editor.try_restore_workspace()", patch)
        # The same opt-in keeps a dev tab off Auto Attach's single shared editor,
        # which would make dev tabs in different projects mirror one screen.
        self.assertIn("!mash_dev_tab && !attaches_elsewhere", patch)

    def test_both_builds_and_the_cache_use_one_ordered_patch_list(self):
        carry = (PACKAGING / "carry.sh").read_text()
        common = (PACKAGING / "build-common.sh").read_text()
        patches = subprocess.run(
            ["bash", "-c", 'source "$1"; mash_fresh_patches', "bash", str(PACKAGING / "carry.sh")],
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
        self.assertEqual("fresh-explorer-clipboard", patches[-1])
        self.assertLess(patches.index("fresh-reveal-in-finder"), patches.index("fresh-explorer-clipboard"))
        for patch in patches:
            self.assertTrue((PACKAGING / "patches" / f"{patch}.patch").is_file())
        # GPL-2.0 section 2(a) is discharged through the shipped source archive,
        # and that notice is the only place a user learns what was changed. A
        # patch added to the list but not to the notice is a silent disclosure
        # gap -- which is how fresh-explorer-clipboard went unlisted for weeks.
        notice = (PACKAGING / "fresh-gpl-notice.txt").read_text()
        for patch in patches:
            self.assertIn(f"{patch}.patch", notice)
        # Source presence check and the macOS apply loop both use the helper.
        self.assertEqual(2, carry.count("for name in $(mash_fresh_patches); do"))
        self.assertIn('patches="$(mash_fresh_patches)"', common)
        self.assertIn("for p in $patches", common)  # cache invalidation
        self.assertIn("for name in $patches", common)  # apply loop


def resolved_extra_depends(build):
    """extra_depends as the control file receives it.

    The build script composes it from shell variables, so substitute every
    $name with the name="..." assignment in the same script: the string inside
    the .deb is what matters, not how it was assembled.
    """
    extra = re.search(r'extra_depends="([^"]+)"', build).group(1)
    for name in set(re.findall(r"\$(\w+)", extra)):
        assignment = re.search(rf'(?m)^{name}="([^"]+)"', build)
        assert assignment, f"extra_depends uses ${name} but build-linux.sh never assigns it"
        extra = extra.replace(f"${name}", assignment.group(1))
    return extra


class HostUtilityDependsTest(unittest.TestCase):
    """The host utilities arrive through apt, and under the right names.

    Mash does not vendor these and first-run setup cannot install them without
    elevation (R8), so on Linux the package's Depends is the only thing that
    puts them on the machine. Before this they were in neither place: the
    wizard reported them missing and nothing ever installed them.
    """

    def setUp(self):
        self.depends = resolved_extra_depends((PACKAGING / "build-linux.sh").read_text())

    def test_every_host_utility_is_a_dependency(self):
        for package in ("git", "zoxide", "eza", "fzf", "fd-find", "bat",
                        "ripgrep", "jq", "git-delta", "gopls"):
            with self.subTest(package=package):
                self.assertRegex(self.depends, rf"(^|[, ]){re.escape(package)}($|[, ])")

    def test_gh_is_bundled_not_a_host_dependency(self):
        """Mash ships its own pinned gh; an apt gh would only shadow nothing."""
        self.assertNotRegex(self.depends, r"(^|[, ])gh($|[, ])")

    def test_debian_names_are_used_not_command_names(self):
        """Three of these are not named after the command they provide.

        `fd` and `bat` are taken in the archive, so Debian ships fd-find and
        bat. `delta` is an unrelated 2006 file-comparison tool: depending on it
        installs the wrong program under a name Mash's git config then calls.
        """
        self.assertNotRegex(self.depends, r"(^|[, ])fd($|[, ])")
        self.assertNotRegex(self.depends, r"(^|[, ])rg($|[, ])")
        self.assertNotRegex(self.depends, r"(^|[, ])delta($|[, ])")
        self.assertIn("git-delta", self.depends)
        self.assertIn("fd-find", self.depends)
        self.assertIn("ripgrep", self.depends)

    def test_rust_analyzer_is_not_a_dependency(self):
        """noble ships no rust-analyzer package; depending on it would make
        letsmash uninstallable."""
        self.assertNotIn("rust-analyzer", self.depends)

    def test_shfmt_is_a_pinned_download_not_a_dependency(self):
        """Fedora 45 retired shfmt, so every Linux installs Mash's own pin."""
        self.assertNotRegex(self.depends, r"(^|[, ])shfmt($|[, ])")
        self.assertNotIn("'shfmt'", (LINUX / "arch" / "PKGBUILD.in").read_text())
        self.assertNotRegex((LINUX / "rpm" / "letsmash.spec").read_text(), r"(?m)^Requires:.*shfmt")

    def test_renamed_commands_are_resolved_before_use(self):
        """Depending on fd-find and bat is not enough: Ubuntu installs them as
        fdfind and batcat, and the file picker calls them by name."""
        helper = (PACKAGING / "helpers" / "telescope-files").read_text()
        self.assertIn("mash_tool fd fdfind", helper)
        self.assertIn("mash_tool bat batcat", helper)
        self.assertIn("TELESCOPE_FD", helper)
        files_rs = (PACKAGING / "plugins" / "telescope" / "src" / "files.rs").read_text()
        self.assertIn("TELESCOPE_FD", files_rs)
        self.assertIn("fdfind", files_rs)


class FontDependsTest(unittest.TestCase):
    """CJK and Thai text must not arrive as boxes on a fresh Linux install.

    Mash speaks 15 languages, four of which need glyphs Ubuntu does not ship by
    default (ja, ko, zh-CN and th). Ghostty falls back to fontconfig per missing
    glyph, so the fonts themselves are the dependency: without them the wizard
    and the terminal render tofu, and nothing tells the user to install fonts.
    """

    def setUp(self):
        self.depends = resolved_extra_depends((PACKAGING / "build-linux.sh").read_text())

    def test_cjk_and_thai_fonts_are_dependencies(self):
        for package in ("fonts-noto-cjk", "fonts-thai-tlwg"):
            with self.subTest(package=package):
                self.assertIn(package, self.depends)

    def test_fonts_reach_the_control_file(self):
        # The composed value is only a dependency if the sed that renders
        # control.in actually substitutes it into @EXTRA_DEPENDS@.
        build = (PACKAGING / "build-linux.sh").read_text()
        self.assertIn('s#@EXTRA_DEPENDS@#$extra_depends#', build)


class SharedPayloadCatalogTest(unittest.TestCase):
    """The runtime catalog must travel with every payload, not just macOS.

    mash-voice-model reads defaults/pi/catalog from the resource root. The macOS
    adapter used to copy it itself and the Linux adapter never did, so dictation
    setup failed on Linux with "catalog.json is missing from the bundle".
    """

    def test_both_adapters_use_the_shared_stager(self):
        common = (PACKAGING / "build-common.sh").read_text()
        self.assertIn("mash_stage_pi_voice_catalog()", common)
        self.assertIn('mash_stage_pi_voice_catalog "$res"', common)
        # The macOS adapter no longer copies the catalog itself: it calls the
        # shared runtime stager, which does it for both platforms.
        build = (PACKAGING / "build.sh").read_text()
        self.assertIn('mash_stage_runtimes "$app/Contents/Resources" "$target"', build)
        self.assertNotIn('mash_stage_pi_voice_catalog "$app/Contents/Resources"', build)

    def test_payload_verifier_requires_the_catalog(self):
        common = (PACKAGING / "build-common.sh").read_text()
        self.assertIn("defaults/pi/catalog/catalog.json", common)


class AptPublishWorkflowTest(unittest.TestCase):
    def test_publisher_accepts_release_asset_arch_names_and_pins_host_key(self):
        publisher = (PACKAGING / "apt" / "publish.sh").read_text()
        self.assertIn("*-linux-amd64.deb", publisher)
        self.assertIn("*-linux-arm64.deb", publisher)
        self.assertIn("StrictHostKeyChecking=yes", publisher)
        self.assertIn("MASH_APT_KNOWN_HOSTS_FILE", publisher)

    def test_release_is_not_public_until_apt_import_and_smoke_succeed(self):
        workflow = (PACKAGING.parent / ".github" / "workflows" / "artifacts.yml").read_text()
        publish_job = workflow.index("  publish-apt:")
        smoke = workflow.index("./packaging/tests/apt-upgrade-smoke.sh")
        release_job = workflow.index("  publish-release:")
        public_flip = workflow.index("--draft=false", release_job)
        self.assertLess(publish_job, smoke)
        self.assertLess(smoke, release_job)
        self.assertIn("needs: [setup, attach-release, publish-apt]", workflow[release_job:])
        self.assertGreater(public_flip, release_job)


class AppIdConsistencyTest(unittest.TestCase):
    """The desktop entry, the icons and the Ghostty config must agree.

    GNOME associates a window with its launcher through StartupWMClass, which
    must equal the Wayland app-id Ghostty is told to use. If these drift, the
    launcher shows a generic icon and a second window group appears.
    """

    def test_app_id_matches_the_build_script(self):
        self.assertIn(f'appid="{APP_ID}"', BUILD.read_text())

    def test_linux_ghostty_config_declares_the_same_class(self):
        config = PACKAGING / "defaults" / "ghostty" / "config.linux"
        if not config.exists():
            self.skipTest("config.linux is added by the Linux defaults unit")
        text = config.read_text()
        self.assertRegex(text, rf'(?m)^class\s*=\s*"?{re.escape(APP_ID)}"?$')


class RepositoryConfigurationTest(unittest.TestCase):
    """The package subscribes the machine to Mash's own APT repository.

    These are contract checks on the shipped maintainer scripts: what they
    write, where, and what they must never do. Auditing a real install is
    packaging/tests/verify-linux-installed.sh's job.
    """

    def setUp(self):
        self.postinst = (LINUX / "postinst").read_text()
        self.postrm = (LINUX / "postrm").read_text()
        self.keyring = (LINUX / "letsmash-archive-keyring.gpg").read_bytes()

    def test_scripts_are_executable(self):
        for name in ("postinst", "postrm"):
            with self.subTest(script=name):
                path = LINUX / name
                self.assertTrue(path.exists())
                self.assertTrue(path.stat().st_mode & 0o111, f"{name} is not executable")

    def test_source_names_the_production_repository(self):
        self.assertIn("URIs: https://apt.letsma.sh", self.postinst)
        # The suite is named for the Ubuntu baseline, not "stable": Depends are
        # derived from the build machine's libraries.
        self.assertIn("Suites: noble", self.postinst)
        self.assertIn("Components: main", self.postinst)
        self.assertIn("Architectures: @ARCH@", self.postinst)

    def test_signed_by_points_at_the_shipped_keyring(self):
        keyring_path = "/usr/share/keyrings/letsmash-archive-keyring.gpg"
        self.assertIn(f"Signed-By: {keyring_path}", self.postinst)
        self.assertTrue((LINUX / "letsmash-archive-keyring.gpg").exists())
        self.assertEqual(self.keyring[0], 0x99)

    def test_scripts_never_invoke_a_package_manager(self):
        # Configuring a source must not refresh indices or install anything: a
        # postinst that runs apt deadlocks other package operations. Comments
        # are stripped first: both scripts mention dpkg in prose to explain why
        # the keyring is package-owned.
        def code_only(text):
            return "\n".join(
                line for line in text.splitlines() if not line.lstrip().startswith("#")
            )

        for name, text in (("postinst", self.postinst), ("postrm", self.postrm)):
            code = code_only(text)
            with self.subTest(script=name):
                for command in ("apt-get", "aptitude", "dpkg "):
                    self.assertNotIn(command, code)
                self.assertIsNone(
                    re.search(r"(?m)^\s*apt\s", code),
                    f"{name} invokes apt directly",
                )

    def test_repository_is_configured_once(self):
        # A user who removes the source keeps it removed; repo_add_once is the
        # record of "we already did this", mirroring the ChatGPT package. Purge
        # deletes the record, so a later reinstall configures the source again.
        self.assertIn("repo_add_once", self.postinst)
        self.assertIn("awk", self.postinst)  # preserves unrelated local defaults
        self.assertIn("/etc/default/letsmash", self.postrm)

    def test_purge_removes_the_configuration_and_remove_does_not(self):
        self.assertIn('"${1:-}" = "purge"', self.postrm)
        self.assertIn("/etc/apt/sources.list.d/letsmash.sources", self.postrm)
        self.assertIn("/etc/default/letsmash", self.postrm)
        self.assertIn("repo_add_once", self.postrm)
        self.assertIn("awk", self.postrm)  # preserves unrelated local defaults

    def test_build_stages_the_scripts_and_the_keyring(self):
        build = BUILD.read_text()
        self.assertIn("DEBIAN/$script", build)
        self.assertIn("sed \"s/@ARCH@/$debarch/g\"", build)
        self.assertIn("usr/share/keyrings/letsmash-archive-keyring.gpg", build)



# Commands the payload runs rather than links. Every package format must bring
# them, whatever the distribution calls the package.
RUNTIME_COMMANDS = ("ca-certificates", "rsync", "xdg-utils", "wl-clipboard")


class PayloadArchiveTest(unittest.TestCase):
    """build-linux.sh writes the tree the RPM and the AUR recipe repackage."""

    def setUp(self):
        self.text = BUILD.read_text()

    def test_payload_is_named_like_the_release_assets(self):
        self.assertIn('payload="$root/dist/${pkgname}-${version}-linux-${debarch}.tar.gz"', self.text)

    def test_payload_holds_no_debian_metadata(self):
        self.assertIn("--exclude=./DEBIAN", self.text)
        # The APT keyring is staged after the payload is written, so no other
        # distribution receives Mash's APT trust anchor.
        self.assertLess(self.text.index("gzip -n >\"$payload\""),
                        self.text.index("usr/share/keyrings/letsmash-archive-keyring.gpg"))

    def test_payload_is_root_owned_and_reproducible(self):
        for flag in ("--sort=name", '--mtime="@$SOURCE_DATE_EPOCH"', "--owner=0",
                     "--group=0", "--numeric-owner", "gzip -n"):
            with self.subTest(flag=flag):
                self.assertIn(flag, self.text)
        self.assertLess(self.text.index("export SOURCE_DATE_EPOCH"), self.text.index("--sort=name"))


class RpmSpecTest(unittest.TestCase):
    def setUp(self):
        self.spec = (LINUX / "rpm" / "letsmash.spec").read_text()
        self.requires = re.findall(r"(?m)^Requires:\s+(\S+)", self.spec)

    def test_name_version_and_payload_come_from_the_builder(self):
        self.assertRegex(self.spec, rf"(?m)^Name:\s+{PACKAGE_NAME}$")
        self.assertRegex(self.spec, r"(?m)^Version:\s+%\{mash_version\}$")
        self.assertRegex(self.spec, r"(?m)^Source0:\s+%\{mash_payload\}$")
        builder = (PACKAGING / "build-rpm.sh").read_text()
        self.assertIn('--define "mash_version $version"', builder)
        self.assertIn('--define "mash_payload $name"', builder)

    def test_prebuilt_binaries_are_not_rewritten(self):
        for macro in ("debug_package", "_build_id_links none", "__brp_strip ",
                      "__brp_mangle_shebangs", "__brp_python_bytecompile"):
            with self.subTest(macro=macro):
                self.assertIn(f"%global {macro}", self.spec)

    def test_automatic_elf_requirements_stay_enabled(self):
        self.assertNotRegex(self.spec, r"(?im)^AutoReq(?:Prov)?:\s*(no|0)$")
        self.assertIn("%global __provides_exclude_from ^/opt/letsmash/", self.spec)
        for package in ("gtk4", "libadwaita", "curl") + RUNTIME_COMMANDS:
            with self.subTest(package=package):
                self.assertIn(package, self.requires)
        self.assertRegex(self.spec, r"(?m)^Requires:\s+glibc >= 2\.39$")

    def test_files_cover_the_payload(self):
        for entry in ("/opt/letsmash", "%{_datadir}/applications/app.mash.Mash.desktop",
                      "%{_datadir}/icons/hicolor/*/apps/app.mash.Mash.png",
                      "%{_datadir}/fonts/truetype/meslo-lg-nerd-font"):
            with self.subTest(entry=entry):
                self.assertRegex(self.spec, rf"(?m)^{re.escape(entry)}$")

    def test_no_scriptlets_and_no_repository(self):
        for section in ("%post", "%preun", "%postun", "%pretrans", "%posttrans"):
            with self.subTest(section=section):
                self.assertNotRegex(self.spec, rf"(?m)^{section}\b")
        self.assertNotIn("/etc/yum.repos.d", self.spec)

    def test_rpm_asset_matches_the_update_notice(self):
        builder = (PACKAGING / "build-rpm.sh").read_text()
        self.assertIn('dest="$root/dist/letsmash-$version-linux-$debarch.rpm"', builder)
        notice = (PACKAGING / "helpers" / "mash-update-notice").read_text()
        self.assertIn("letsmash-$candidate-linux-$arch.rpm", notice)
        self.assertIn("gh attestation verify", notice)


class ArchRecipeTest(unittest.TestCase):
    def setUp(self):
        self.recipe = (LINUX / "arch" / "PKGBUILD.in").read_text()

    def test_prebuilt_package_follows_the_aur_bin_convention(self):
        self.assertRegex(self.recipe, r"(?m)^pkgname=letsmash-bin$")
        self.assertRegex(self.recipe, r"(?m)^provides=\('letsmash'\)$")
        self.assertRegex(self.recipe, r"(?m)^conflicts=\('letsmash'\)$")
        self.assertRegex(self.recipe, r"(?m)^options=\('!strip' '!debug'\)$")

    def test_source_is_the_released_payload_with_its_checksum(self):
        self.assertIn('_payload="letsmash-${pkgver}-linux-amd64.tar.gz"', self.recipe)
        self.assertIn("https://github.com/LuisAlejandro/mash/releases/download/${pkgver}/${_payload}",
                      self.recipe)
        self.assertRegex(self.recipe, r"(?m)^sha256sums=\('@SHA256@'\)$")
        self.assertNotIn("SKIP", self.recipe)

    def test_runtime_dependencies_match_the_deb(self):
        for package in ("gtk4", "libadwaita", "alsa-lib", "vulkan-icd-loader", "curl", "'glibc>=2.39'") + RUNTIME_COMMANDS:
            with self.subTest(package=package):
                self.assertIn(package if package.startswith("'") else f"'{package}'", self.recipe)

    def test_files_are_extracted_as_root_under_fakeroot(self):
        # cp -a would record the builder's uid; bsdtar under fakeroot does not.
        self.assertIn('noextract=("${_payload}")', self.recipe)
        self.assertIn('bsdtar -xpf "${srcdir}/${_payload}" -C "${pkgdir}"', self.recipe)
        self.assertNotRegex(self.recipe, r"(?m)^install=")

    def test_render_fills_the_version_and_checksum(self):
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            payload = Path(tmp) / "letsmash-9.8.7-linux-amd64.tar.gz"
            payload.write_bytes(b"payload")
            subprocess.run([str(LINUX / "arch" / "render.sh"), str(payload), tmp],
                           check=True, capture_output=True)
            text = (Path(tmp) / "PKGBUILD").read_text()
        self.assertIn("pkgver=9.8.7\n", text)
        self.assertIn(f"sha256sums=('{hashlib.sha256(b'payload').hexdigest()}')", text)
        self.assertNotIn("@", text.split("# Maintainer:")[1].split("\n", 1)[1])

    def test_render_refuses_other_architectures(self):
        result = subprocess.run([str(LINUX / "arch" / "render.sh"),
                                 "letsmash-1.0.0-linux-arm64.tar.gz", "/nonexistent"],
                                capture_output=True)
        self.assertNotEqual(0, result.returncode)


if __name__ == "__main__":
    unittest.main()
