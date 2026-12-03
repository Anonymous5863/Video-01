#!/bin/bash
# push_chunks.sh SRC_DIR BRANCH : publish files on an orphan branch in pushes of <~800 MB (GitHub rejects huge pushes)
SRC="$1"; B="$2"; set -e
git checkout -q --orphan "$B"; git rm -rq --cached . >/dev/null 2>&1 || true; rm -rf out; mkdir -p out
git commit -q --allow-empty -m "results"; git push -q -f origin HEAD:refs/heads/$B
batch=0; n=0
find "$SRC" -type f \( -name '*.mp4' -o -name '*.json' -o -name '*.txt' \) -size -95M | sort > /tmp/push_list
while read -r f; do
  rel="out/$(basename "$f")"; cp -f "$f" "$rel"; git add "$rel"; batch=$((batch + $(stat -c %s "$rel"))); n=$((n+1))
  if [ $batch -gt 800000000 ]; then git commit -q -m "results part"; git push -q origin HEAD:refs/heads/$B; batch=0; fi
done < /tmp/push_list
git commit -q -m "results part" || true; git push -q origin HEAD:refs/heads/$B; echo "published $n files to $B"
