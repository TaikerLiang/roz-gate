#!/bin/sh
# `claude --version` as the pinned candidate images have it (#479), for
# spec_eval.py's CLI version check: `generate --claude <this file>`. The runs
# use the images' claude, not the host's. Only `--version` is accepted. The
# image ids and the CLI are read from manifest.json, never written here, and
# every candidate image must give the same line.
set -u
if [ "$#" -ne 1 ] || [ "$1" != "--version" ]; then
    echo "claude-version.sh: only --version is accepted" >&2
    exit 2
fi
manifest="$(cd "$(dirname "$0")/.." && pwd)/manifest.json"
read_manifest='
import json, sys
c = json.load(open(sys.argv[1]))["containers"]["candidate"]
print(" ".join(c["cli"]))
for task in sorted(c["images"]):
    print(c["images"][task])
'
lines=$(python3 -c "$read_manifest" "$manifest") || exit 1
cli=$(printf '%s\n' "$lines" | head -n 1)
ids=$(printf '%s\n' "$lines" | tail -n +2)
if [ -z "$ids" ]; then
    echo "claude-version.sh: the manifest names no candidate image" >&2
    exit 1
fi
first=""
for id in $ids; do
    case $id in
        sha256:*) ;;
        *) echo "claude-version.sh: $id is not an image id" >&2; exit 1 ;;
    esac
    name="spec479-version-$(od -An -N6 -tx1 /dev/urandom | tr -d ' \n')"
    # shellcheck disable=SC2086  # the manifest's CLI argv, word by word
    line=$(docker run --rm --network none --user 1000:1000 --platform linux/amd64 \
        --name "$name" "$id" $cli --version) || exit 1
    if [ -z "$first" ]; then
        first=$line
    elif [ "$line" != "$first" ]; then
        echo "claude-version.sh: the candidate images give different versions" >&2
        exit 1
    fi
done
printf '%s\n' "$first"
