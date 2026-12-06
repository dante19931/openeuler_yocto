#!/usr/bin/env bash
set -euo pipefail

project=$(cd "$(dirname "$0")/.." && pwd -P)
bundle=${1:-$project/offline}
mkdir -p "$bundle"
bundle=$(realpath -e "$bundle")
command -v zstd >/dev/null
[[ ! -e $bundle/SHA256SUMS ]] || {
    printf 'Choose an empty output directory. Existing archive manifest found in %s\n' "$bundle" >&2
    exit 2
}
names=(poky downloads sstate toolchains host spacemit-host firmware rootfs)
for name in "${names[@]}"; do
    [[ -d $project/resources/$name ]] || { printf 'Missing resource %s\n' "$name" >&2; exit 2; }
    [[ ! -e $bundle/$name.tar.zst.part0000 ]] || { printf 'Archive already exists for %s\n' "$name" >&2; exit 2; }
done
staging=$(mktemp -d "$bundle/.pack.XXXXXX")
trap 'rm -rf "$staging"' EXIT
for name in "${names[@]}"; do
    tar --sparse -cf - -C "$project/resources" "$name" |
        zstd -T2 -6 -c |
        split -b 1900M -d -a 4 - "$staging/$name.tar.zst.part"
    cat "$staging/$name.tar.zst.part"* | zstd -dc | tar -tf - >/dev/null
    printf 'Packed and verified %s\n' "$name"
done
(cd "$staging" && sha256sum -- *.part*) > "$staging/SHA256SUMS"
printf '%s\n' "${names[@]}" > "$staging/archives.txt"
mv "$staging/"* "$bundle/"
