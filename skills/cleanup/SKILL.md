---
name: cleanup
description: Reclaim disk and de-clutter git repos by finding and removing merged git worktrees, their now-merged local branches, and plain scratch dirs (`.tmp` logs/run output/caches that aren't worktrees). Use when the disk is filling up, when `git worktree list` / `git branch` are bloated with stale agent or task worktrees (`agent-*`, `tester-*`, `issue-*`), or when asked to "clean up git" / free space. Full procedure is in worktrees.md.
---

# Cleanup

Removes **merged** git worktrees and their merged branches to reclaim disk and
de-clutter branch lists. Built for repos that accumulate dozens of throwaway
worktrees from coding agents. Safe because merged work is already reachable from
the default branch.

## Golden rules

- **Only remove worktrees whose work is committed AND merged into the default branch**
  (`origin/<default>`, usually `origin/main`). Both conditions, always.
- **Never discard uncommitted changes — never pass `--force`.** A worktree with
  uncommitted local edits is "dirty": leave it alone. Uncommitted edits are not stored
  by git, cannot be recovered once deleted, and may well be valuable. This is the
  hardest rule here.
- **Always use `git worktree remove`, never `rm -rf`.** `rm -rf` leaves dangling
  worktree registrations and stale branch refs; `git worktree remove` cleans both.
- **Deleting a merged branch is lossless** — its commits already live in the default
  branch.

- **Dirty worktrees are removed only with the owner's explicit OK for that area, and only
  after a backup**: `scripts/stale_dirs.py --apply` saves `git diff HEAD --binary`, untracked
  files and a bundle of unpushed commits to `/data/backup/...` first. Even then, never
  remove a dirty worktree without backing it up.
- **Squash merges count as merged.** Most agent PRs are squash-merged, so the ancestry
  check alone misses ~90% of them; also accept a HEAD that equals a merged PR's
  `headRefOid` (`gh pr list --state merged --json headRefOid`).

## Scripts

- `scripts/merged_worktrees.sh <repo> [--apply]`: removes worktrees that are clean,
  merged (ancestor or squash-merged PR head), idle 2+ days and not any process's cwd,
  then deletes merged branches. Without `--apply` it is a dry run.
- `scripts/stale_dirs.py --root DIR | --paths-file FILE --days N --backup DIR [--apply]`:
  clears stale task dirs (plain scratch, clones and worktrees, with dirty ones backed up
  first). It keeps note and cache dirs, dirs that are a process's cwd, and broken git dirs.

## Reference

- **[worktrees.md](worktrees.md)** — copy-pasteable procedure: find the space hogs,
  list every worktree, classify each entry as a worktree (merged/unmerged/dirty) or
  plain scratch, remove only clean+merged worktrees (never dirty) and stale scratch
  (keeping caches/content/notes), prune stale entries, then delete the merged branches.
  It also covers where space goes on Alexey's Hetzner box (agent homes, logs, Docker) and the
  gotchas from the 2026-12-09 run.
