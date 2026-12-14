# Publishing MirrOS desktop packages

These files target a published stable release. Generating them does not publish
to either community catalog. Keep the catalog version behind development until
the corresponding binaries are available.

## Refresh from a release

Run from a checkout of the release tag so that the MIT license matches the
version shipped. On Arch Linux with `base-devel`, Node.js and GitHub CLI:

```bash
set -eu
version="$(node -p 'require("./package.json").version')"
tmp="$(mktemp -d)"
win="Mirros-$version-Windows.exe"
deb="Mirros-$version-Linux-x64.deb"
gh release download "v$version" -D "$tmp" -p SHA256SUMS.txt -p "$win" -p "$deb"
(cd "$tmp" && sha256sum "$win" "$deb") > "$tmp/verified.txt"
while IFS= read -r line; do grep -Fxq -- "$line" "$tmp/SHA256SUMS.txt"; done < "$tmp/verified.txt"
node scripts/update-packaging.mjs --version "$version" --checksums "$tmp/verified.txt"
(cd packaging/aur && makepkg --printsrcinfo > .SRCINFO)
node --test tests/packaging_manifests.test.mjs
```

## Arch User Repository

Check [mirros-bin](https://aur.archlinux.org/packages/mirros-bin) for existing
maintainers before submitting. Copy `packaging/aur/PKGBUILD` and
`packaging/aur/.SRCINFO` to the package checkout. Run `makepkg --cleanbuild`
as an unprivileged user with the declared dependencies installed. Check the
package with `namcap` and test it in a clean Arch environment. Follow the
[AUR submission guidelines](https://wiki.archlinux.org/title/AUR_submission_guidelines)
using a registered AUR SSH key. Submit only the recipe and metadata, never the
downloaded binaries or built package.

## Windows Package Manager

Copy all three YAML files from `packaging/winget` to
`manifests/c/Cristiant2608/MirrOS/<version>/` in a fork of
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs).
On Windows x64, run `winget validate --manifest <directory>` and test the
portable install, `mirros` command and uninstall in Windows Sandbox. Follow
[Microsoft's submission process](https://learn.microsoft.com/en-us/windows/package-manager/package/repository)
to open the catalog pull request. Confirm the package appears in the catalog
before advertising installation by ID.
