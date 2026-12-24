# Mash for Fedora: an RPM of the prebuilt Linux payload.
#
# packaging/build-rpm.sh renders nothing: it passes the version and the payload
# archive in as macros. The payload is the tree the Ubuntu .deb installs, built
# and audited once by packaging/build-linux.sh, so this spec only places files.
# That is why it is not an official Fedora package -- those must build from
# source -- and why every RPM post-processing step that would rewrite a
# prebuilt binary is turned off below.

# Prebuilt and already stripped: no debuginfo, no build-id links, no strip.
%global _binary_payload w3.zstdio
%global debug_package %{nil}
%global _build_id_links none
%global __brp_strip %{nil}
%global __brp_strip_comment_note %{nil}
%global __brp_strip_static_archive %{nil}
# The bundled Python venvs and Node tree are finished: their shebangs and
# bytecode are exactly what the launcher expects, and $ORIGIN RPATHs are how
# the terminal finds its own gtk4-layer-shell.
%global __brp_mangle_shebangs %{nil}
%global __brp_python_bytecompile %{nil}
%global __brp_check_rpaths %{nil}

# Keep automatic ELF Requires. Private libraries must not satisfy other RPMs.
%global __provides_exclude_from ^/opt/letsmash/
# npm ships both architectures in prebuilds, even on an ARM host.
%ifarch aarch64
%global foreign_node linux-x64
%else
%global foreign_node linux-arm64
%endif
%global __requires_exclude_from ^/opt/letsmash/node/.*(musl|%{foreign_node})
# SONAMEs supplied privately by Ghostty, Python/Tk and Pi Voice. The ELF
# auditor still checks their runtime resolution and external dependencies.
%global __requires_exclude ^(libgtk4-layer-shell[.]so|libpython3[.]13[.]so[.]1[.]0|libtcl9(tk9)?[.]0[.]so|libggml(-base)?[.]so)[(]

Name:           letsmash
Version:        %{mash_version}
Release:        %{?mash_release}%{!?mash_release:1}
Summary:        Mash, a desktop workspace for AI coding agents
License:        GPL-3.0-only
URL:            https://letsma.sh
Source0:        %{mash_payload}
ExclusiveArch:  x86_64 aarch64

# The payload is built on Ubuntu 24.04; its binaries need that glibc or newer.
Requires:       glibc >= 2.39
Requires:       gtk4
Requires:       libadwaita
Requires:       hicolor-icon-theme
# Commands the payload runs rather than links: rsync seeds ~/.mash, xdg-open
# opens files, wl-copy carries Wayland selections, curl checks for releases.
Requires:       ca-certificates
Requires:       curl
Requires:       rsync
Requires:       xdg-utils
Requires:       wl-clipboard
# The host utilities, unversioned like the .deb and Homebrew. By package name,
# not by command path: /usr/bin/bat is also provided by bacula-console-bat, an
# unrelated program dnf could pick. Fedora shares Debian's three renames.
# rust-analyzer and shfmt are pinned downloads on every Linux instead.
Requires:       git
Requires:       zoxide
Requires:       eza
Requires:       fzf
Requires:       fd-find
Requires:       bat
Requires:       ripgrep
Requires:       jq
Requires:       git-delta
Requires:       gopls

%description
Mash is an isolated desktop environment for AI coding agents: a pinned
terminal frontend, a Herdr workspace with panes and tabs, the Pi agent,
and the Fresh editor, all sharing one writable data folder in ~/.mash.

Product files live in /opt/letsmash and are read-only. Everything Mash
writes lives under ~/.mash, which the package never touches: upgrades
and removal leave your configuration, credentials and workspaces alone.

%prep

%build

%install
mkdir -p %{buildroot}
tar -xzf %{SOURCE0} -C %{buildroot} --no-same-owner

# Desktop database, icon cache and font cache are refreshed by Fedora's own
# file triggers, so there are no scriptlets. Mash also configures no package
# repository on Fedora: updates are announced from GitHub releases.
%files
/opt/letsmash
%{_datadir}/applications/app.mash.Mash.desktop
%{_datadir}/icons/hicolor/*/apps/app.mash.Mash.png
%dir %{_datadir}/fonts/truetype
%{_datadir}/fonts/truetype/meslo-lg-nerd-font
