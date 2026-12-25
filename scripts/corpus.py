#!/usr/bin/env python3
"""Builds the Perusal QA corpus: a fake history and the requests on it.

    build                 the history in a local bare repository (.build/corpus.git), no network
    check                 build, then verify SHAs against refs.lock, comment anchors and file counts
    lock                  rewrite refs.lock after an intended change
    recreate              push the branches and open every request that is missing (idempotent)
    reset [SLUG...]       force the branches back to their canonical final state
    features              rewrite FEATURES.md from corpuslib/features.py and pulls.json
    status                each request with its state and CI
    activity ...          things a tester does to a live request: push-more, force-push, reply,
                          set-status, close, reopen

Token: GH_TOKEN or GITHUB_TOKEN (scopes: repo, workflow). Repository: --repo, CORPUS_REPO or `origin`.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True

from corpuslib import scenarios  # noqa: E402
from corpuslib.features import render  # noqa: E402
from corpuslib.forge import ForgeError, GitHub  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, ".build", "corpus.git")
LOCK = os.path.join(ROOT, "refs.lock")
PULLS = os.path.join(ROOT, "pulls.json")


def git(*args, check=True, directory=BUILD, **kwargs):
    done = subprocess.run(["git", "-C", directory, *args], capture_output=True, text=True, **kwargs)
    if check and done.returncode:
        sys.exit(f"git {' '.join(args[:3])}: {done.stderr.strip()}")
    return done.stdout.strip()


def build():
    history, requests = scenarios.build()
    history.refs = {
        (name.replace("refs-final/", "refs/final/") if name.startswith("refs-final/") else f"refs/heads/{name}"): c
        for name, c in history.refs.items()
    }
    os.makedirs(os.path.dirname(BUILD), exist_ok=True)
    history.write(BUILD)
    return history, requests


def ref_lines(history):
    return "".join(f"{c.sha} {name}\n" for name, c in sorted(history.refs.items()))


# ------------------------------------------------------------------------------------------- remote

def repo_name(explicit):
    if explicit or os.environ.get("CORPUS_REPO"):
        return explicit or os.environ["CORPUS_REPO"]
    url = git("remote", "get-url", "origin", directory=ROOT)
    found = re.search(r"github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/?$", url)
    if not found:
        sys.exit(f"cannot tell the repository from origin ({url}); pass --repo owner/name")
    return found.group(1)


def push(forge, specs, force=True):
    if not specs:
        return
    options = []
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        helper = '!f(){ echo username=x-access-token; echo "password=${GH_TOKEN:-$GITHUB_TOKEN}"; };f'
        options = ["-c", "credential.helper=", "-c", f"credential.helper={helper}"]
    specs = [("+" if force else "") + spec for spec in specs]
    for attempt in range(4):
        done = subprocess.run(["git", "-C", BUILD, *options, "push", "--quiet", forge.git_url, *specs],
                              capture_output=True, text=True)
        if done.returncode == 0:
            return
        time.sleep(2 ** (attempt + 1))
    sys.exit(f"push failed: {done.stderr.strip()}")


def remote_heads(forge):
    out = git("ls-remote", "--heads", forge.git_url)
    return {line.split("\t")[1][len("refs/heads/"):]: line.split("\t")[0] for line in out.splitlines()}


# -------------------------------------------------------------------------------------- discussion

def line_of(text, needle, after=1):
    for number, line in enumerate(text.splitlines(), 1):
        if number >= after and needle in line:
            return number
    raise ValueError(f"no line containing {needle!r}")


def anchor(request, thread):
    """(line, start_line, side) on the request as it is first opened."""
    if thread.file_level:
        return None, None, "RIGHT"
    commit = request.head if thread.side == "new" else request.start
    path = thread.old_path if thread.side == "old" and thread.old_path else thread.path
    text = commit.text(path)
    start = line_of(text, thread.start) if thread.start else None
    return line_of(text, thread.at, start or 1), start, "RIGHT" if thread.side == "new" else "LEFT"


def discuss(forge, request, number, wait_bot):
    """Posts whatever of the discussion is not there yet, so an interrupted run can be repeated."""
    said = {c["body"] for c in forge.conversation(number)}
    for body in request.conversation:
        if body not in said:
            forge.comment(number, body)
    if not request.threads and not request.bot_thread_reply:
        return
    existing = forge.inline_comments(number)
    by_body = {c["body"]: c for c in existing}
    for thread in request.threads:
        root = by_body.get(thread.body)
        if root is None:
            line, start, side = anchor(request, thread)
            root = forge.inline(number, request.head.sha, thread.path, thread.body, line, side, start)
        answered = {c["body"] for c in existing if c.get("in_reply_to_id") == root["id"]}
        for reply in thread.replies:
            if reply not in answered:
                forge.reply(number, root["id"], reply)
        for emoji in thread.reactions:
            try:
                forge.react(root["id"], emoji)
            except ForgeError as error:
                print(f"  warning: reaction not added: {error}")
        if thread.resolve:
            try:
                forge.resolve(number, root["id"])
            except ForgeError as error:
                print(f"  warning: thread not resolved: {error}")
    if request.bot_thread_reply:
        deadline = time.time() + wait_bot
        while True:
            comments = forge.inline_comments(number)
            bot = next((c for c in comments if c["user"]["type"] == "Bot" and not c.get("in_reply_to_id")), None)
            if bot:
                if request.bot_thread_reply not in {c["body"] for c in comments}:
                    forge.reply(number, bot["id"], request.bot_thread_reply)
                break
            if time.time() > deadline:
                print("  warning: the bot's review has not arrived; run `recreate` again once Actions has run")
                break
            time.sleep(15)


def recreate(forge, args):
    history, requests = build()
    wanted = [r for r in requests if not args.only or r.slug in args.only]
    existing = forge.requests()
    missing = [r for r in wanted if r.branch not in existing]

    specs = [f"refs/heads/{scenarios.TRUNK}:refs/heads/{scenarios.TRUNK}"]
    for r in missing:
        specs.append(f"refs/heads/{r.branch}:refs/heads/{r.branch}")
        if r.base != scenarios.TRUNK:
            specs.append(f"refs/heads/{r.base}:refs/heads/{r.base}")
    print(f"pushing {len(specs)} branches")
    push(forge, specs)

    for r in wanted:
        info = existing.get(r.branch)
        if info is None:
            info = forge.create(r.title, r.branch, r.base, r.body, r.draft)
            existing[r.branch] = info
            print(f"#{info['number']} {r.slug}: opened")
            if r.labels:
                forge.label(info["number"], r.labels)
            if r.assign_me:
                forge.assign_me(info["number"])
        save_pulls(forge, requests, existing)

    heads = remote_heads(forge)
    for r in wanted:
        info = existing[r.branch]
        number = info["number"]
        if info["state"] != "open":
            continue
        # A request already advanced or rewritten keeps its discussion; posting again would misplace it.
        if heads.get(r.branch) == r.head.sha:
            discuss(forge, r, number, args.wait_bot)
        if r.then in ("advance", "force") and heads.get(r.branch) == r.head.sha:
            push(forge, [f"{r.final.sha}:refs/heads/{r.branch}"], force=r.then == "force")
            print(f"#{number} {r.slug}: {'force-pushed' if r.then == 'force' else 'new commits pushed'}")
        elif r.then in ("merge", "ff"):
            push(forge, [f"{r.final.sha}:refs/heads/{r.base}"], force=False)
            print(f"#{number} {r.slug}: merged")
        elif r.then == "close":
            forge.close(number)
            print(f"#{number} {r.slug}: closed")
    write_features(forge)


def save_pulls(forge, requests, existing):
    numbers = {r.slug: existing[r.branch]["number"] for r in requests if r.branch in existing}
    with open(PULLS, "w") as handle:
        json.dump({"repo": forge.repo, "pulls": numbers}, handle, indent=2)
        handle.write("\n")


def write_features(forge=None):
    with open(PULLS) as handle:
        data = json.load(handle)
    _, requests = scenarios.build()
    with open(os.path.join(ROOT, "FEATURES.md"), "w") as handle:
        handle.write(render(requests, data["repo"], data["pulls"]))


def reset(forge, args):
    _, requests = build()
    existing = forge.requests()
    heads = remote_heads(forge)
    specs = [f"refs/heads/{scenarios.TRUNK}:refs/heads/{scenarios.TRUNK}"]
    for r in requests:
        if args.slugs and r.slug not in args.slugs:
            continue
        info = existing.get(r.branch)
        merged = bool(info and info["merged"])
        head = r.final if r.then in ("advance", "force") else r.head
        if heads.get(r.branch) != head.sha:
            specs.append(f"{head.sha}:refs/heads/{r.branch}")
        if r.base != scenarios.TRUNK and not merged and heads.get(r.base) != r.base_commit.sha:
            specs.append(f"{r.base_commit.sha}:refs/heads/{r.base}")
    push(forge, specs)
    print("\n".join(specs))


# ------------------------------------------------------------------------------------------ activity

def add_commit(forge, branch, amend):
    """A new (non-deterministic) commit on the live branch; with `amend` it replaces the tip."""
    git("fetch", "--quiet", "--force", forge.git_url, f"refs/heads/{branch}:refs/activity/tip")
    tip = git("rev-parse", "refs/activity/tip")
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    blob = git("hash-object", "-w", "--stdin", input=f"QA activity at {stamp}\n")
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(BUILD, "activity-index"),
               GIT_AUTHOR_NAME="QA Tester", GIT_AUTHOR_EMAIL="qa@lanternfish.example",
               GIT_COMMITTER_NAME="QA Tester", GIT_COMMITTER_EMAIL="qa@lanternfish.example")
    git("read-tree", tip, env=env)
    git("update-index", "--add", "--cacheinfo", f"100644,{blob},docs/qa-activity/{stamp}.md", env=env)
    tree = git("write-tree", env=env)
    parent = git("rev-parse", f"{tip}^") if amend else tip
    commit = git("commit-tree", tree, "-p", parent, "-m", f"qa: activity {stamp}", env=env)
    push(forge, [f"{commit}:refs/heads/{branch}"], force=amend)
    print(f"{branch} is now {commit[:12]}")


def activity(forge, args):
    existing = forge.requests()
    branch = f"corpus/pr/{args.slug}"
    if branch not in existing:
        sys.exit(f"no request for {args.slug}")
    info = existing[branch]
    number = info["number"]
    if args.action in ("push-more", "force-push"):
        build()
        add_commit(forge, branch, args.action == "force-push")
    elif args.action == "reply":
        roots = [c for c in forge.inline_comments(number) if not c.get("in_reply_to_id")]
        text = args.value or f"QA reply at {time.strftime('%H:%M:%S', time.gmtime())}"
        if roots:
            forge.reply(number, roots[0]["id"], text)
        else:
            forge.comment(number, text)
    elif args.action == "set-status":
        forge.set_status(info["head"], args.value or "pending", "corpus/manual", "set by corpus.py")
    elif args.action == "close":
        forge.close(number)
    elif args.action == "reopen":
        forge.reopen(number)
    print(forge.url(number))


def status(forge, _args):
    for branch, info in sorted(forge.requests().items(), key=lambda item: item[1]["number"]):
        state = "merged" if info["merged"] else info["state"]
        ci = ", ".join(f"{name}={result}" for name, result in forge.checks(info["head"]))
        print(f"#{info['number']:<4}{state:<8}{branch.removeprefix('corpus/pr/'):<16}{ci or 'no checks'}")


# ------------------------------------------------------------------------------------------- checks

def check(_args):
    history, requests = build()
    problems = []
    with open(LOCK) as handle:
        if handle.read() != ref_lines(history):
            problems.append("the SHAs differ from refs.lock (run `lock` if the change is intended)")
    for r in requests:
        target = r.base_commit or history.refs[f"refs/heads/{r.base}"]
        base = git("merge-base", target.sha, r.head.sha)
        for thread in r.threads:
            if thread.file_level:
                continue
            line, start, side = anchor(r, thread)
            paths = [p for p in (thread.old_path, thread.path) if p]
            diff = git("diff", "-U3", "-M", base, r.head.sha, "--", *paths)
            column = 1 if side == "RIGHT" else 0
            spans = [(int(m[column * 2]), int(m[column * 2 + 1] or 1)) for m in
                     re.findall(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", diff, re.M)]
            if not any(a <= (start or line) and line < a + n for a, n in spans):
                problems.append(f"{r.slug}: {thread.path}:{line} ({side}) is outside the diff")
        if r.slug == "huge":
            count = len(git("diff", "--name-status", "-M", base, r.head.sha).splitlines())
            if count != 10000:
                problems.append(f"huge: {count} changed files, expected 10000")
    print("\n".join(problems) or f"ok: {len(history.refs)} refs, {len(requests)} requests")
    sys.exit(1 if problems else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", help="owner/name")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "check", "lock", "features", "status"):
        commands.add_parser(name)
    create = commands.add_parser("recreate")
    create.add_argument("--only", nargs="+", metavar="SLUG")
    create.add_argument("--wait-bot", type=int, default=240, help="seconds to wait for the bot's review")
    restore = commands.add_parser("reset")
    restore.add_argument("slugs", nargs="*")
    act = commands.add_parser("activity")
    act.add_argument("action", choices=["push-more", "force-push", "reply", "set-status", "close", "reopen"])
    act.add_argument("slug")
    act.add_argument("value", nargs="?", help="reply text, or the status state")
    args = parser.parse_args()

    if args.command in ("build", "lock"):
        history, _ = build()
        if args.command == "lock":
            with open(LOCK, "w") as handle:
                handle.write(ref_lines(history))
        print(ref_lines(history), end="")
        return
    if args.command == "check":
        return check(args)
    if args.command == "features":
        return write_features()
    forge = GitHub(repo_name(args.repo))
    try:
        {"recreate": recreate, "reset": reset, "activity": activity, "status": status}[args.command](forge, args)
    except ForgeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
