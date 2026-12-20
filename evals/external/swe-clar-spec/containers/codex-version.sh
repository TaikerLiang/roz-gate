#!/bin/sh
# `codex --version` as the pinned evaluator image has it (#479), for
# spec_eval.py's CLI version check: `generate --codex <this file>`. The runs
# and judgments use the image's codex, not the host's. Only `--version` is
# accepted. The image id and the CLI are read from manifest.json, never
# written here.
set -u
if [ "$#" -ne 1 ] || [ "$1" != "--version" ]; then
    echo "codex-version.sh: only --version is accepted" >&2
    exit 2
fi
manifest="$(cd "$(dirname "$0")/.." && pwd)/manifest.json"
read_manifest='
import json, sys
c = json.load(open(sys.argv[1]))["containers"]["evaluator"]
print(" ".join(c["cli"]))
print(c["image"])
'
lines=$(python3 -c "$read_manifest" "$manifest") || exit 1
cli=$(printf '%s\n' "$lines" | head -n 1)
id=$(printf '%s\n' "$lines" | tail -n +2)
case $id in
    sha256:*) ;;
    *) echo "codex-version.sh: $id is not an image id" >&2; exit 1 ;;
esac
name="spec479-version-$(od -An -N6 -tx1 /dev/urandom | tr -d ' \n')"
# shellcheck disable=SC2086  # the manifest's CLI argv, word by word
exec docker run --rm --network none --user 1000:1000 --name "$name" "$id" $cli --version
