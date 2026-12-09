#!/usr/bin/env python3
"""Clean stale agent/task dirs under a root (default ~/work) or from --paths-file.

Entry is old if nothing at depth <= 2 (and the git index) changed in DAYS days.
- empty / plain dir           -> delete
- git clone, clean, pushed    -> delete
- git worktree, clean         -> git worktree remove (fallback: delete + prune); branch kept
- dirty / unpushed            -> back up source (diff, untracked, bundle) to BACKUP, then delete
Skips any dir that is the cwd of a running process.
usage: stale_dirs.py [--apply] [--days N] [--root DIR | --paths-file FILE] [--backup DIR]
Without --apply it only counts (but that runs `git status`, which resets idle time).
"""
import argparse, os, shutil, subprocess, sys, time, tarfile

ap = argparse.ArgumentParser()
ap.add_argument("--apply", action="store_true")
ap.add_argument("--days", type=int, default=14)
ap.add_argument("--root", default=os.path.expanduser("~/work"))
ap.add_argument("--paths-file")
ap.add_argument("--backup", default="/data/backup/work-dirty")
a = ap.parse_args()
cut = time.time() - a.days * 86400
SKIP_DIRS = {"node_modules", ".venv", "venv", "__pycache__", ".next", "dist", "build", ".tox", ".mypy_cache", ".pytest_cache"}

cwds = set()
for p in os.listdir("/proc"):
    if p.isdigit():
        try: cwds.add(os.readlink(f"/proc/{p}/cwd"))
        except OSError: pass

def newest(path, depth=2):
    m = os.lstat(path).st_mtime
    if depth == 0: return m
    try:
        for e in os.scandir(path):
            try:
                m = max(m, e.stat(follow_symlinks=False).st_mtime)
                if e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS:
                    m = max(m, newest(e.path, depth - 1))
            except OSError: pass
    except OSError: pass
    return m

def git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True)
    return r.returncode, r.stdout

def busy(path):
    return any(c == path or c.startswith(path + "/") for c in cwds)

def backup(path, name):
    os.makedirs(a.backup, exist_ok=True)
    out = os.path.join(a.backup, name + ".tgz")
    _, diff = git(path, "diff", "HEAD", "--binary")
    _, untracked = git(path, "ls-files", "--others", "--exclude-standard", "-z")
    _, head = git(path, "rev-parse", "HEAD")
    with tarfile.open(out, "w:gz") as t:
        import io
        for nm, data in (("HEAD.txt", head), ("uncommitted.diff", diff)):
            b = data.encode(); ti = tarfile.TarInfo(nm); ti.size = len(b); t.addfile(ti, io.BytesIO(b))
        for f in untracked.split("\0"):
            fp = os.path.join(path, f)
            if f and os.path.isfile(fp) and os.path.getsize(fp) < 50_000_000:
                t.add(fp, arcname="untracked/" + f)
    # unpushed commits (clones only; worktree branches live on in the parent repo)
    if os.path.isdir(os.path.join(path, ".git")):
        rc, out2 = git(path, "log", "--branches", "--not", "--remotes", "--oneline")
        if out2.strip():
            git(path, "bundle", "create", os.path.join(a.backup, name + ".bundle"), "--branches", "--not", "--remotes")
    return out

stats = {}
def count(k, n=1): stats[k] = stats.get(k, 0) + n

entries = [l.strip() for l in open(a.paths_file) if l.strip()] if a.paths_file else [os.path.join(a.root, n) for n in sorted(os.listdir(a.root))]
for path in entries:
    name = path.strip("/").replace("/", "__")
    if not os.path.isdir(path) or os.path.islink(path): continue
    if busy(path): count("skip-busy"); continue
    gitp = os.path.join(path, ".git")
    m = newest(path)
    # NOTE: never run `git status` before this check: it refreshes the index and resets idle time.
    if m > cut: count("skip-recent"); continue
    kind = "plain"
    if os.path.isfile(gitp): kind = "worktree"
    elif os.path.isdir(gitp): kind = "clone"
    dirty = False
    if kind != "plain":
        rc, st = git(path, "status", "--porcelain")
        if rc != 0: kind = "broken-git"
        else:
            dirty = bool(st.strip())
            if kind == "clone":
                _, unp = git(path, "log", "--branches", "--not", "--remotes", "--oneline")
                dirty = dirty or bool(unp.strip())
            if kind == "worktree":
                rc2, br = git(path, "symbolic-ref", "-q", "HEAD")
                if rc2 != 0:  # detached: keep commits reachable via backup bundle-less ref
                    _, h = git(path, "rev-parse", "HEAD")
                    rc3, _ = git(path, "branch", "-r", "--contains", h.strip())
                    _, cont = git(path, "branch", "-a", "--contains", h.strip())
                    if not cont.strip():
                        git(path, "update-ref", f"refs/backup/work/{name}", h.strip()) if a.apply else None
    if kind == "broken-git":
        count("skip-broken-git"); continue
    if kind == "plain" and any(k in os.path.basename(path) for k in ("memory","plan","wiki","spec","playwright","source-content","content-2-","legacy-","cache")):
        count("keep-notes-cache"); continue
    count(f"{kind}{'-dirty' if dirty else ''}")
    if not a.apply: continue
    if dirty:
        backup(path, name)
    if kind == "worktree":
        _, parent = git(path, "rev-parse", "--git-common-dir")
        rc, _ = git(path, "worktree", "remove", "--force", path) if dirty else git(path, "worktree", "remove", path)
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)
            subprocess.run(["git", "--git-dir", parent.strip(), "worktree", "prune"], capture_output=True)
    else:
        shutil.rmtree(path, ignore_errors=True)
    count("removed")

print(stats)
