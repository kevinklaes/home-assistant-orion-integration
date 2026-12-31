#!/bin/sh
# Prints the section of one version in CHANGELOG.md, without its heading.
#
# usage: scripts/changelog-section.sh <version> [changelog]
#
# The section starts at the line "## <version>", alone or followed by a space
# and more text, and ends before the next line that starts with "## ". Blank
# lines around it are left out. The version is compared literally, not as a
# pattern: 2.0.1 is not 2.0.10.
#
# Exits 1, with nothing on stdout, when the section is missing or empty.
# scripts/github-release.sh uses this for the notes of a release.
set -eu

if [ $# -lt 1 ] || [ $# -gt 2 ] || [ -z "$1" ]; then
  echo "usage: $0 <version> [changelog]" >&2
  exit 2
fi
changelog=${2:-CHANGELOG.md}
if [ ! -r "$changelog" ]; then
  echo "cannot read $changelog" >&2
  exit 1
fi

# Through the environment, because awk -v would interpret backslashes.
HEADING="## $1" awk '
  BEGIN { heading = ENVIRON["HEADING"] }
  { sub(/\r$/, "") }
  inside && substr($0, 1, 3) == "## " { exit }
  inside {
    lines[++n] = $0
    if ($0 ~ /[^ \t]/) { if (!first) first = n; last = n }
    next
  }
  $0 == heading || substr($0, 1, length(heading) + 1) == heading " " { inside = 1 }
  END {
    if (!first) {
      print "the changelog has " (inside ? "an empty" : "no") " section \"" heading "\"" | "cat >&2"
      exit 1
    }
    for (i = first; i <= last; i++) print lines[i]
  }
' "$changelog"
