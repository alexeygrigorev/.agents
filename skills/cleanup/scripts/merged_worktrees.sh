#!/usr/bin/env bash
# usage: merged_worktrees.sh <repo> [--apply]
# Removes only clean + merged (ancestor of origin/main OR head of a merged GitHub PR, i.e. squash-merged) worktrees idle >= 2 days and not used as cwd by any process.
repo="$1"; apply="$2"
cd "$repo" || exit 1
git fetch origin --quiet 2>/dev/null
def=$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main)
top=$(git rev-parse --show-toplevel)
cwds=$(ls -l /proc/*/cwd 2>/dev/null | awk '{print $NF}' | sort -u)
now=$(date +%s)
mp=$(mktemp)
gh pr list --state merged --limit 3000 --json headRefOid -q '.[].headRefOid' > "$mp" 2>/dev/null
sq=0
rm_n=0; skip_dirty=0; skip_unmerged=0; skip_recent=0; skip_busy=0
while read -r path; do
  [ "$path" = "$top" ] && continue
  [ -d "$path" ] || continue
  commit=$(git -C "$path" rev-parse HEAD 2>/dev/null) || continue
  if ! git merge-base --is-ancestor "$commit" "$def" 2>/dev/null; then
    if grep -qxF "$commit" "$mp"; then sq=$((sq+1)); else skip_unmerged=$((skip_unmerged+1)); continue; fi
  fi
  if [ -n "$(git -C "$path" status --porcelain 2>/dev/null)" ]; then skip_dirty=$((skip_dirty+1)); continue; fi
  gd=$(git -C "$path" rev-parse --absolute-git-dir)
  m=$(stat -c %Y "$gd/index" 2>/dev/null || stat -c %Y "$gd/HEAD")
  m2=$(find "$path" -maxdepth 2 -newermt "$(date -d '-2 days' +%F)" -print -quit 2>/dev/null)  # find is bfs: ISO dates only
  if [ $((now - m)) -lt 172800 ] || [ -n "$m2" ]; then skip_recent=$((skip_recent+1)); continue; fi
  if echo "$cwds" | grep -q "^$path\(/\|$\)"; then skip_busy=$((skip_busy+1)); continue; fi
  if [ "$apply" = "--apply" ]; then
    git worktree remove "$path" && rm_n=$((rm_n+1))
  else
    rm_n=$((rm_n+1))
  fi
done < <(git worktree list --porcelain | awk '/^worktree /{print $2}')
git worktree prune
# merged branches
br=0
if [ "$apply" = "--apply" ]; then
  while read -r b; do
    [ -z "$b" ] && continue
    case "$b" in main|master|${def#origin/}) continue;; esac
    git merge-base --is-ancestor "$b" "$def" || continue
    git branch -d "$b" >/dev/null 2>&1 || git branch -D "$b" >/dev/null 2>&1 && br=$((br+1))
  done < <(git branch --merged "$def" | grep -v '^[*+]' | sed 's/^ *//')
fi
echo "$repo: squashmerged=$sq removable=$rm_n dirty=$skip_dirty unmerged=$skip_unmerged recent=$skip_recent busy=$skip_busy branches_deleted=$br"
