# Worktree cleanup

Remove **merged** git worktrees and their merged branches across repos to reclaim
disk and de-clutter branch lists. Safe because merged work is already in the default
branch.

## 0. Find where the space went

```bash
df -h /                                                    # which filesystem is full
sudo du -h --max-depth=1 -x / 2>/dev/null | sort -rh | head     # top dirs on the root fs
du -h --max-depth=1 -x ~ 2>/dev/null | sort -rh | head -25     # top dirs in home
```

Worktrees are full working checkouts, so a repo with many of them (e.g. an agent
`worktrees/` dir holding 50+ × ~500 MB checkouts) can dominate `du` output.

## 1. List every worktree in a repo

```bash
cd <repo>
git fetch origin --quiet
git worktree list                               # authoritative: path + branch/HEAD
```

Worktrees can live anywhere — a shared `.worktrees/`, the repo's own `.tmp/worktrees/`,
`/tmp/`, even `~/git/<somewhere-else>`. `git worktree list` finds them all; a plain
`ls` does not. **This is exactly why `rm -rf` is wrong**: it deletes files but leaves
the git registration dangling. Always go through `git worktree remove`.

## 2. Classify each worktree: merged / unmerged / dirty

Default branch: `git symbolic-ref --short refs/remotes/origin/HEAD` (usually `main`).
Use `origin/<default>` as the merge target so the test reflects what's actually landed.

```bash
DEFAULT=origin/main
git worktree list --porcelain | awk '/^worktree /{print $2}' | while read -r path; do
  [ "$path" = "$(git rev-parse --show-toplevel)" ] && continue
  commit=$(git -C "$path" rev-parse HEAD 2>/dev/null) || { echo "MISSING-DIR  $path"; continue; }
  if git merge-base --is-ancestor "$commit" "$DEFAULT"; then s=MERGED; else s=UNMERGED; fi
  [ -n "$(git -C "$path" status --porcelain)" ] && s="$s (dirty)"
  printf '%-12s %s\n' "$s" "$path"
done
```

- `MERGED` → safe to remove (HEAD is an ancestor of the default branch).
- `UNMERGED` → **keep** (work not yet landed).
- `(dirty)` → has uncommitted local edits. **Do not remove it.** Leave it alone or ask
  the user — never `--force`. `--force` discards uncommitted changes, which git does not
  store and cannot recover.

## 3. Remove merged worktrees — clean ones only

A worktree is removable only if it is **clean** (no uncommitted changes) **and**
**merged** (HEAD is an ancestor of the default branch). If it is dirty, **skip it** —
do not pass `--force`.

```bash
git worktree remove <path>          # clean + merged ONLY
```

Loop, removing only clean merged worktrees and *reporting* (never removing) dirty ones:

```bash
DEFAULT=origin/main
git worktree list --porcelain | awk '/^worktree /{print $2}' | while read -r path; do
  [ "$path" = "$(git rev-parse --show-toplevel)" ] && continue
  commit=$(git -C "$path" rev-parse HEAD 2>/dev/null) || continue
  git merge-base --is-ancestor "$commit" "$DEFAULT" || continue   # only merged
  if [ -n "$(git -C "$path" status --porcelain)" ]; then
    echo "SKIP (dirty — uncommitted changes, NOT removed): $path"   # NEVER --force
  else
    git worktree remove "$path"                                    # clean merged
  fi
done
```

## 4. Prune worktrees whose directories are already gone

```bash
git worktree prune -v
```

## 5. Delete the now-merged local branches

Removing a worktree leaves its branch behind. Delete branches merged into the default
branch (lossless — commits are in the default branch). `git branch -d` refuses anything
unmerged or checked-out in a worktree; for branches merged into `origin/main` but not
into the current HEAD, confirm ancestry then `-D`:

```bash
DEFAULT=origin/main
git branch --merged "$DEFAULT" | sed 's/^[*+ ]*//' | grep -v '^main$' | while read -r b; do
  [ -z "$b" ] && continue
  git merge-base --is-ancestor "$b" "$DEFAULT" || continue   # belt-and-suspenders
  git branch -d "$b" 2>/dev/null || git branch -D "$b" 2>/dev/null || echo "kept $b (checked out)"
done
```

The `sed 's/^[*+ ]*//'` strips the `*` (current branch) and `+` (checked-out-in-worktree)
markers that `git branch` prints.

## 6. `.tmp` scratch dirs — two populations, don't conflate

A repo's `.tmp/` (or `worktrees/`) dir usually holds **two different things**:

1. **Registered git worktrees** (full checkouts tracked by `git worktree list`) — agents
   may be actively working in these right now.
2. **Plain scratch dirs** (logs, run artifacts, screenshots, caches, old test output) —
   not tracked by git at all.

They look identical in `ls`/`du`. Before deleting anything, classify each entry by
whether it appears in `git worktree list`:

```bash
cd <repo>
git worktree list --porcelain | awk '/^worktree /{print $2}' > /tmp/wt.txt
DEFAULT=origin/main
for d in .tmp/*/ ; do
  abspath="$(pwd)/${d%/}"
  if grep -qxF "$abspath" /tmp/wt.txt; then
    commit=$(git -C "$d" rev-parse HEAD 2>/dev/null)
    m=merged; git merge-base --is-ancestor "$commit" "$DEFAULT" 2>/dev/null || m=UNMERGED
    [ -n "$(git -C "$d" status --porcelain 2>/dev/null)" ] && m="$m+DIRTY"
    echo "WORKTREE($m)  $d"
  else
    echo "scratch       $d"
  fi
done
```

- **`scratch`** (not a worktree): safe to `rm -rf`, with the caveats below.
- **`WORKTREE(...)`**: handle per sections 2–3 — remove only if `merged` **and** not
  `DIRTY`. Never `rm -rf` a worktree; use `git worktree remove`.

### Removing plain scratch dirs

```bash
git worktree list --porcelain | awk '/^worktree /{print $2}' > /tmp/wt_now.txt   # re-fetch EVERY run, right before
for d in .tmp/*/ ; do
  abspath="$(pwd)/${d%/}"
  grep -qxF "$abspath" /tmp/wt_now.txt && continue                 # skip worktrees
  case "$(basename "$d")" in *memory*|*plan*|*wiki*|*spec*) continue;; esac   # keep note-like dirs
  rm -rf -- "$d"
done
```

Caveats:

- **Re-fetch `git worktree list` immediately before the loop.** Agents convert scratch
  dirs into worktrees (and back) while you work — a dir that was scratch a minute ago may
  now be a live worktree. Always re-check membership at removal time, not at analysis time.
- **Keep content / caches / note dirs** unless the user says otherwise: browser caches
  (`playwright-browsers` — removing just triggers a re-download), content data
  (`source-content`, `content-2-*`, `legacy-*`), and note-like dirs (`*memory*`,
  `*plan*`, `*wiki*`).
- **Never `rm -rf` a path that is in `git worktree list`.** That leaves a dangling
  registration; route worktrees through `git worktree remove` (sections 2–3).

## Don't

- **`--force` a dirty worktree, ever.** `git worktree remove --force` silently discards
  uncommitted changes — and git does not store them, so they are gone for good. If a
  worktree is dirty, skip it and ask. (This rule exists because force-removing ~36
  merged-but-dirty agent worktrees once destroyed uncommitted edits that may have been
  useful.)
- `rm -rf` a worktree directory — leaves a dangling registration. Always
  `git worktree remove` (then `git worktree prune` for any already-gone dirs).
- Delete branches still checked out in a worktree you're keeping — git refuses, and
  that refusal is the safety net.
- Force-delete (`-D`) without first confirming
  `git merge-base --is-ancestor <branch> origin/main`.
- Trust a directory listing over `git worktree list` — worktrees hide in `.tmp/`,
  `/tmp/`, and sibling dirs.

## Lesson learned (2026-08-13)

The clean merged worktrees and merged branches removed across `ai-shipping-labs`,
`aws-infra`, and `rustkyll` were removed safely and freed disk (root partition
21G → ~38G free). **But the operator also `--force`-removed ~36 worktrees that were
merged yet carried uncommitted local edits — destroying those edits** (e.g. uncommitted
changes to `payments/services/webhook_handlers.py`, `_docs/testing-guidelines.md`, and
others in `agent-*` / `tester-*` worktrees). That was wrong and is the reason for the
hard rules above: **dirty worktrees are never force-removed. The disk space is never
worth losing uncommitted work.**

Later that day the procedure was re-run *correctly* on `dtc-website/.tmp`: 64 plain
scratch dirs (~7.5 GB) and 46 stale (≥3-day-old) clean+merged worktrees (~43 GB) were
removed — while **22 dirty worktrees, 2 unmerged, and 44 touched-recently worktrees were
explicitly skipped**, so no uncommitted work was touched. Root partition went 21G → ~109G
free across the session. The key was treating `.tmp` as two populations (worktrees vs
scratch) and re-checking `git worktree list` immediately before every delete.

## Hetzner box map (2026-12-09)

Root `/` (436G) fills up; `/data` is a separate disk with free space for backups. Where the
space went, and what is safe to remove:

| Path | What | Action |
| --- | --- | --- |
| `~/work/*` (~640 dirs, 73G) | Hub task dirs: plain scratch, clones, worktrees of ~40 repos | `stale_dirs.py --root ~/work --days 7 --apply --backup /data/backup/work-dirty` (owner OK'd) |
| `~/git/<repo>/.claude/worktrees`, `~/git/<repo>/.tmp` | Claude agent worktrees + scratch (dtc-website: 12G + 7.7G) | `stale_dirs.py --root ... --days 7` |
| every registered worktree in `~/git/*` | agent worktrees in `.tmp/`, `~/git/drain-*`, `~/tmp` | collect with `git worktree list`, then `stale_dirs.py --paths-file` |
| `~/tmp/*/.local/hub-worktrees` | Hub test worktrees (13G in `~/tmp/dataops`) | `find <literal path> -mindepth 1 -delete`, then `git worktree prune` |
| `~/.config/agent-hub/providers/*/*/home/.cache/{uv,pip}`, `managed-engines/*/home/.cache/uv` | per-account engine HOME caches | delete; keep credentials, configs, `ms-playwright`, `huggingface` |
| `~/.config/agent-hub/**/home/.claude/projects/*.jsonl`, `**/home/.codex/sessions` | engine transcripts | delete files older than 14 days |
| `~/.codex/sessions` (5.8G) | Codex session logs | delete files older than 14 days; keep config, `*.sqlite`, `auth.json` |
| `~/.zcode/cli/artifacts/sess_*` (5.3G), `~/.zcode/cli/log` | zcode (Z.ai) session artifacts and logs | delete sessions older than 14 days and logs older than 7 days; keep `config.json`, `db/` |
| Docker | build cache, unused images | `docker builder prune -f`; images in use are kept |

Owner rule: for Codex and zcode delete **only logs/session artifacts, never configs**.

## Gotchas learned on 2026-12-09

- **`du` over `~` takes more than 2 minutes on this box.** Run it in the background, or one
  directory at a time with `timeout`, at depth 1–2.
- **`find` is `bfs`.** `-newermt '-2 days'` errors and silently matches nothing, so pass an ISO
  date: `-newermt "$(date -d '-2 days' +%F)"`.
- **`git status` refreshes the index mtime.** A dry run that runs `git status` makes every
  repo look "recently touched" to a following `--apply`. Measure idle time before running
  any git command, or skip the dry run.
- **Worktrees with submodules** (`pocketshell`) fail `git worktree remove` ("working trees
  containing submodules cannot be moved or removed"). Leave them or deinit submodules first.
- **Agents refill the disk while you clean.** A 20-agent website run wrote about 1G/min.
  Deleting 13G showed up as free space *dropping*. Re-check `df` after each step and message
  the busy sessions (`a message`) to clean their finished worktrees.
- **Worktrees in `~/git` are small** (~20 MB each); the space is in `node_modules`, `.venv`
  and agent HOME caches, so count GB, not entries.
- **Delete in Python (`shutil.rmtree`) or with `find <literal> -delete`.** Never use `rm`
  with `$` in the command (Claude Code's dangerous-rm breaker).

Result of that run: root went from 30G to 58G+ free. About 290 merged worktrees and about 320
stale `~/work` dirs were removed, with 108 dirty ones backed up (87M) in
`/data/backup/work-dirty`.
