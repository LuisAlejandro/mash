# >>> maintainer-tools:ops-docker BEGIN
# Managed by maintainer-tools 0.4.4. Do not edit directly.

PROJECT_NAME ?= mash
all_ps_hashes = $(shell docker ps -q)

image:
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml build \
		--build-arg UID=$(shell id -u) \
		--build-arg GID=$(shell id -g)

start:
	@if [ -z "$(img_hash)" ]; then\
		make image;\
	fi
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml up \
		--remove-orphans --no-build --detach

stop:
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml stop

down:
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml down \
		--remove-orphans

destroy:
	@echo
	@echo "WARNING!!!"
	@echo "This will stop and delete all containers, images and volumes related to this project."
	@echo
	@read -p "Press ctrl+c to abort or enter to continue." -n 1 -r
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml down \
		--rmi all --remove-orphans --volumes

cataplum:
	@echo
	@echo "WARNING!!!"
	@echo "This will stop and delete all containers, images and volumes present in your system."
	@echo
	@read -p "Press ctrl+c to abort or enter to continue." -n 1 -r
	@if [ -n "$(all_ps_hashes)" ]; then\
		docker kill $(shell docker ps -q);\
	fi
	@docker compose -p $(PROJECT_NAME) -f docker-compose.yml down \
		--rmi all --remove-orphans --volumes
	@docker system prune -a -f --volumes
# <<< maintainer-tools:ops-docker END

# >>> maintainer-tools:ops-release BEGIN
# Managed by maintainer-tools 0.4.4. Do not edit directly.

release:
	@./scripts/release.sh $${VERSION_TYPE}

release-patch:
	@./scripts/release.sh patch $${APP_NAME}

release-minor:
	@./scripts/release.sh minor $${APP_NAME}

release-major:
	@./scripts/release.sh major $${APP_NAME}



undo-release:
	@: "$${VERSION:?Set VERSION=x.y.z before running make undo-release}"
	@VERSION=$${VERSION} ./scripts/rollback.sh release
# <<< maintainer-tools:ops-release END

# Not managed by maintainer-tools: this repo's release gate. It lints, runs
# every suite and builds the macOS app (scripts/release-preflight.sh); its first
# step is scripts/preflight.sh, the same offline check .github/workflows/release.yml
# runs at the tag, so local and CI still cannot drift apart on consistency.
release-preflight:
	@./scripts/release-preflight.sh

# Every test in the repository, on any platform that can host them. This is the
# single entry point CI calls, so a suite cannot be skipped in one lane only.
test:
	@./scripts/test.sh

# Native Linux package for this machine's architecture. Runs on Ubuntu 24.04
# x86_64 or arm64 only; the macOS build stays in packaging/build.sh. Writes the
# .deb and the distro-neutral payload the RPM and AUR recipes repackage.
package-linux:
	@./packaging/build-linux.sh

# Fedora RPM from that payload. Runs on Fedora (rpm-build) of the same arch.
package-rpm:
	@./packaging/build-rpm.sh $${PAYLOAD:?Set PAYLOAD=dist/letsmash-<version>-linux-<arch>.tar.gz}

# Arch letsmash-bin PKGBUILD from the x86_64 payload. Build it, and write its
# .SRCINFO, on Arch: makepkg -f && makepkg --printsrcinfo >.SRCINFO
package-aur:
	@./packaging/linux/arch/render.sh $${PAYLOAD:?Set PAYLOAD=dist/letsmash-<version>-linux-amd64.tar.gz} $${OUT:-dist/aur}

export PACKAGE ?= $(DEB)

# Launch the built package (.deb, .rpm or .pkg.tar.zst) inside a synthetic Xorg
# and Wayland session.
session-smoke:
	@./packaging/tests/linux-session-smoke.sh "$${PACKAGE:?Set PACKAGE to a .deb, .rpm or .pkg.tar.zst}" xorg
	@./packaging/tests/linux-session-smoke.sh "$${PACKAGE:?Set PACKAGE to a .deb, .rpm or .pkg.tar.zst}" wayland

# Audit a built package (.deb, .rpm or .pkg.tar.zst). Libraries resolve
# against this machine, so run it where the package's dependencies are present.
verify-linux:
	@./packaging/tests/verify-linux-installed.sh "$${PACKAGE:?Set PACKAGE to a .deb, .rpm or .pkg.tar.zst}"

# Deliver built packages to Mash's APT repository, so an installed machine picks
# them up through its ordinary system update. Needs MASH_APT_HOST and
# MASH_APT_USER (and MASH_APT_KEY for CI). See packaging/apt/README.md.
publish-apt:
	@: "$${VERSION:?Set VERSION=x.y.z before running make publish-apt}"
	@./packaging/apt/publish.sh $${VERSION} $${DIST:-dist}
