#!/usr/bin/env bash
set -euo pipefail

project=$(cd "$(dirname "$0")/.." && pwd -P)
bundle=${1:-$project/offline}
bundle=$(realpath -e "$bundle")
command -v zstd >/dev/null
[[ -r $bundle/SHA256SUMS && -r $bundle/archives.txt ]] || {
    printf 'Missing offline/SHA256SUMS or offline/archives.txt in %s\n' "$bundle" >&2
    exit 2
}
(cd "$bundle" && sha256sum -c SHA256SUMS)
mkdir -p "$project/resources"
staging=$(mktemp -d "$project/resources/.restore.XXXXXX")
trap 'rm -rf "$staging"' EXIT
while IFS= read -r name; do
    [[ $name =~ ^[a-z][a-z0-9-]*$ ]] || { printf 'Invalid resource name\n' >&2; exit 2; }
    [[ ! -e $project/resources/$name ]] || {
        printf 'Resource already exists, skipping %s\n' "$name"
        continue
    }
    parts=("$bundle/$name.tar.zst.part"*)
    [[ -f ${parts[0]} ]] || { printf 'Missing archive for %s\n' "$name" >&2; exit 2; }
    cat "${parts[@]}" | zstd -dc | tar --no-same-owner -xf - -C "$staging"
    [[ -d $staging/$name && ! -L $staging/$name ]]
    mv "$staging/$name" "$project/resources/$name"
    printf 'Restored %s\n' "$name"
done < "$bundle/archives.txt"
