#!/usr/bin/env bash
# Record which SKILL.md files each upstream repository contains, and at which commit.
# Only git trees are fetched: no skill text is downloaded, executed or stored.
#
# Usage: snapshot-upstream.sh <sources-file> <output-dir>
# A repository that cannot be read keeps its previous snapshot and makes the script exit 1.
set -uo pipefail
export LC_ALL=C GIT_TERMINAL_PROMPT=0

sources_file=$1
out=$2
summary=${GITHUB_STEP_SUMMARY:-/dev/stdout}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$out"
failed=0

{
  echo "| Repository | Commit | Skills | Added | Removed | Changed | Licence files |"
  echo "|---|---|---|---|---|---|---|"
} >> "$summary"

while read -r repo; do
  slug=${repo/\//__}
  clone=$tmp/$slug.git
  if ! timeout 300 git clone --quiet --bare --depth 1 --filter=blob:none \
        "https://github.com/$repo" "$clone" ||
     ! commit=$(git -C "$clone" rev-parse HEAD) ||
     ! git -C "$clone" ls-tree -r --format='%(path)%x09%(objectname)' HEAD > "$tmp/tree"; then
    echo "::error::Could not read $repo; its previous snapshot was kept"
    echo "| $repo | unreadable | | | | | |" >> "$summary"
    failed=1
    continue
  fi

  new=$tmp/$slug.tsv
  old=$out/$slug.tsv
  [[ -f $old ]] || : > "$old"
  awk -F'\t' '$1 ~ /(^|\/)SKILL\.md$/' "$tmp/tree" | sort > "$new"
  awk -F'\t' 'tolower($1) ~ /(^|\/)(licen[cs]e|copying)[^\/]*$/' "$tmp/tree" | sort > "$out/$slug.licences.tsv"

  read -r added removed changed < <(awk -F'\t' '
    FILENAME == ARGV[1] { before[$1] = $2; next }
    !($1 in before) { a++; next }
    { if (before[$1] != $2) c++; delete before[$1] }
    END { for (p in before) r++; print a+0, r+0, c+0 }' "$old" "$new")

  echo "$commit" > "$out/$slug.commit"
  mv "$new" "$old"
  echo "| $repo | ${commit:0:12} | $(wc -l < "$old") | $added | $removed | $changed | $(wc -l < "$out/$slug.licences.tsv") |" >> "$summary"
done < <(grep -Ev '^[[:space:]]*(#|$)' "$sources_file")

exit "$failed"
