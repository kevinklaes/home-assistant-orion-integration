#!/bin/sh
# Makes the GitHub release v$VERSION, with its section of CHANGELOG.md as the
# notes. When the release exists already, nothing changes.
# .github/workflows/release.yml runs it; tests/test_release_scripts.py tests it
# with a stand-in for gh.
#
# Input, all from the environment:
#   VERSION    the version, without a "v"
#   COMMIT     the commit that gets the tag, when the tag doesn't exist yet
#   GH_REPO    owner/repository
#   GH_TOKEN   a token that may write releases there; only gh reads it
set -eu
cd "$(dirname "$0")/.."

: "${COMMIT:?is not set}" "${GH_REPO:?is not set}"
case ${VERSION:-} in
  '' | null | *[!A-Za-z0-9.]*)
    echo "not a version: '${VERSION:-}'" >&2
    exit 1
    ;;
esac
tag=v$VERSION

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Only "not found" means that there is no release yet. After any other error
# we don't know, so nothing is made.
if gh api "repos/$GH_REPO/releases/tags/$tag" >/dev/null 2>"$tmp/error"; then
  echo "Release $tag exists already, nothing to do."
  exit 0
fi
if ! grep -qF '(HTTP 404)' "$tmp/error"; then
  echo "could not look up release $tag:" >&2
  cat "$tmp/error" >&2
  exit 1
fi

# The notes come first: without them there is no release.
scripts/changelog-section.sh "$VERSION" >"$tmp/notes.md"

gh release create "$tag" --title "$tag" --notes-file "$tmp/notes.md" --target "$COMMIT"
