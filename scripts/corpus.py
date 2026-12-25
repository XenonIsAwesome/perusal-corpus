#!/usr/bin/env python3
"""Builds the Perusal QA corpus: a fake history and the requests on it.

    build                 the history in a local bare repository (.build/corpus.git), no network
    check                 build, then verify SHAs against refs.lock, comment anchors and file counts
    lock                  rewrite refs.lock after an intended change
    recreate              push the branches and open every request that is missing (idempotent);
                          --dry-run only says what it would do
    reset [SLUG...]       force the branches back to their canonical final state
    features              rewrite FEATURES.md from corpuslib/features.py and pulls.json
    status                each request with its state and CI
    activity ...          things a tester does to a live request: push-more, force-push, rerun-ci,
                          reply, set-status, close, reopen, disposable, merge

    verify                (GitLab) compare the merge requests with the definitions

GitHub (default): token GH_TOKEN or GITHUB_TOKEN (scopes: repo, workflow); repository --repo, CORPUS_REPO
or `origin`.
GitLab (--forge gitlab): GITLAB_TOKEN (scope: api), GITLAB_PROJECT or --repo (group/name), GITLAB_URL
(default https://gitlab.com), optional GITLAB_BOT_TOKEN. See GITLAB.md.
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
from corpuslib.features import render, unmatched  # noqa: E402
from corpuslib.forge import ForgeError, GitHub, plain  # noqa: E402
from corpuslib.gitlab import GitLab  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, ".build", "corpus.git")
LOCK = os.path.join(ROOT, "refs.lock")
PULLS = os.path.join(ROOT, "pulls.json")
GITLAB_PULLS = os.path.join(ROOT, "pulls.gitlab.json")   # per GitLab project, not committed
FEATURES = {"github": "FEATURES.md", "gitlab": "FEATURES-GITLAB.md"}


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
    options = forge.git_options()
    specs = [("+" if force else "") + spec for spec in specs]
    for attempt in range(4):
        done = subprocess.run(["git", "-C", BUILD, *options, "push", "--quiet", forge.git_url, *specs],
                              capture_output=True, text=True)
        if done.returncode == 0:
            return
        time.sleep(2 ** (attempt + 1))
    sys.exit(f"push failed: {done.stderr.strip()}")


def remote_heads(forge):
    out = git(*forge.git_options(), "ls-remote", "--heads", forge.git_url)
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
    said = {plain(c["body"]) for c in forge.conversation(number)}
    for body in request.conversation:
        if body not in said:
            forge.comment(number, body)
    forge.bot_review(number, request)
    if not request.threads and not request.bot_thread_reply:
        return
    existing = forge.threads(number)
    by_body = {root["body"]: root for root in existing}
    for thread in request.threads:
        line, start, side = anchor(request, thread)
        root = by_body.get(forge.thread_body(thread, line, start))
        if root is None:
            root = forge.start_thread(number, request, thread, line, side, start)
        for reply in thread.replies:
            if reply not in root["replies"]:
                forge.reply(number, root, reply)
        for emoji in thread.reactions:
            try:
                forge.react(number, root, emoji)
            except ForgeError as error:
                print(f"  warning: reaction not added: {error}")
        if thread.resolve:
            try:
                forge.resolve(number, root)
            except ForgeError as error:
                print(f"  warning: thread not resolved: {error}")
    if request.bot_thread_reply:
        deadline = time.time() + wait_bot
        while True:
            bot = next((root for root in forge.threads(number) if root["bot"]), None)
            if bot:
                if request.bot_thread_reply not in bot["replies"]:
                    forge.reply(number, bot, request.bot_thread_reply)
                break
            if time.time() > deadline:
                print("  warning: the bot's review has not arrived; run `recreate` again once Actions has run")
                break
            time.sleep(15)


def recreate(forge, args):
    history, requests = build()
    wanted = [r for r in requests if not args.only or r.slug in args.only]
    if args.dry_run:
        return plan(forge, wanted)
    forge.prepare(ROOT)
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
        # Outside the branch above so that a run that stopped here is finished; both calls are idempotent.
        if info["state"] == "open" and r.labels:
            forge.label(info["number"], r.labels)
        if info["state"] == "open" and r.assign_me:
            forge.assign_me(info["number"])
        save_pulls(forge, requests, existing)
        if info["state"] == "open":
            forge.wait_head(info["number"], info["head"])

    heads = remote_heads(forge)
    for r in wanted:
        info = existing[r.branch]
        number = info["number"]
        if info["state"] != "open":
            forge.sync_ci(r, heads.get(r.branch))
            if r.then == "close" and not info["merged"]:
                forge.repair_closed(number, r)
            continue
        # A request already advanced or rewritten keeps its discussion; posting again would misplace it.
        if heads.get(r.branch) == r.head.sha:
            discuss(forge, r, number, args.wait_bot)
        forge.sync_ci(r, heads.get(r.branch))
        if r.then in ("advance", "force") and heads.get(r.branch) == r.head.sha:
            push(forge, [f"{r.final.sha}:refs/heads/{r.branch}"], force=r.then == "force")
            print(f"#{number} {r.slug}: {'force-pushed' if r.then == 'force' else 'new commits pushed'}")
            forge.wait_head(number, r.final.sha)
            forge.sync_ci(r, r.final.sha)
        elif r.then in ("merge", "ff"):
            forge.wait_pipeline(number, r)
            push(forge, [f"{r.final.sha}:refs/heads/{r.base}"], force=False)
            print(f"#{number} {r.slug}: merged")
            forge.wait_merged(number)
        elif r.then == "close":
            forge.wait_pipeline(number, r)
            forge.close(number)
            print(f"#{number} {r.slug}: closed")
    write_features(forge.name)


def plan(forge, wanted):
    """What `recreate` would do, from reads only. Without a token, or a project, everything is new."""
    existing, where = {}, "no credentials: assuming an empty project"
    if forge:
        where = forge.web
        try:
            existing = forge.requests()
        except ForgeError as error:
            if getattr(error, "status", None) != 404:
                raise
            print(f"would create the project {forge.repo}")
    heads = remote_heads(forge) if existing else {}
    after = {"advance": "push new commits", "force": "force-push", "merge": "merge", "ff": "fast-forward merge",
             "close": "close"}
    print(f"dry run against {where}: nothing is written")
    print(f"always: push {scenarios.TRUNK}; re-apply missing labels, assignee, comments, replies and CI statuses")
    if not forge or forge.name == "gitlab":
        print("GitLab: create the project (private) and its main from origin/main if missing; turn Auto DevOps "
              "and source-branch removal off")
    for r in wanted:
        info = existing.get(r.branch)
        steps = [] if info else [f"push {r.branch}", f"open against {r.base}" + (" as a draft" if r.draft else ""),
                                 f"{len(r.conversation)} comments, {len(r.threads)} threads"]
        if info is None or info["state"] == "open" and heads.get(r.branch) == r.head.sha:
            if r.then:
                steps.append(after[r.then])
        print(f"{r.slug:<16}" + (f"exists ({forge.url(info['number'])}); " if info else "")
              + (", ".join(steps) or "nothing to do but check discussion and CI"))
    print(f"{sum(r.branch not in existing for r in wanted)} requests to open, "
          f"{sum(r.branch in existing for r in wanted)} already there")


def save_pulls(forge, requests, existing):
    numbers = {r.slug: existing[r.branch]["number"] for r in requests if r.branch in existing}
    with open(PULLS if forge.name == "github" else GITLAB_PULLS, "w") as handle:
        data = {"repo": forge.repo, "pulls": numbers}
        if forge.name == "gitlab":
            data["web"] = forge.web
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_features(forge="github"):
    _, requests = scenarios.build()
    data = {"repo": None, "pulls": {}}
    path = PULLS if forge == "github" else GITLAB_PULLS
    if os.path.exists(path):
        with open(path) as handle:
            data = json.load(handle)
    outputs = {FEATURES[forge]: render(requests, data["repo"], data["pulls"], forge, data.get("web"))}
    if forge == "gitlab":
        # The committed GitLab document names no project; links for yours go next to the build.
        outputs = {FEATURES[forge]: render(requests, None, {}, forge)}
        if data["pulls"]:
            os.makedirs(os.path.join(ROOT, ".build"), exist_ok=True)
            outputs[os.path.join(".build", FEATURES[forge])] = render(
                requests, data["repo"], data["pulls"], forge, data.get("web"))
    for name, text in outputs.items():
        with open(os.path.join(ROOT, name), "w") as handle:
            handle.write(text)


def reset(forge, args):
    _, requests = build()
    existing = forge.requests()
    heads = remote_heads(forge)
    restored = []
    specs = [f"refs/heads/{scenarios.TRUNK}:refs/heads/{scenarios.TRUNK}"]
    for r in requests:
        if args.slugs and r.slug not in args.slugs:
            continue
        info = existing.get(r.branch)
        merged = bool(info and info["merged"])
        head = r.final if r.then in ("advance", "force") else r.head
        if heads.get(r.branch) != head.sha:
            specs.append(f"{head.sha}:refs/heads/{r.branch}")
        restored.append((r, info, head))
        if r.base != scenarios.TRUNK and not merged and heads.get(r.base) != r.base_commit.sha:
            specs.append(f"{r.base_commit.sha}:refs/heads/{r.base}")
    push(forge, specs)
    print("\n".join(specs))
    for r, info, head in restored:
        if info:
            forge.restore_state(r, info)
            forge.wait_head(info["number"], head.sha) if info["state"] == "open" else None
            forge.sync_ci(r, head.sha)


# ------------------------------------------------------------------------------------------ activity

def add_commit(forge, branch, amend, note=""):
    """A new (non-deterministic) commit on the live branch; with `amend` it replaces the tip."""
    git(*forge.git_options(), "fetch", "--quiet", "--force", forge.git_url, f"refs/heads/{branch}:refs/activity/tip")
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
    commit = git("commit-tree", tree, "-p", parent, "-m", f"qa: activity {stamp}{note}", env=env)
    push(forge, [f"{commit}:refs/heads/{branch}"], force=amend)
    print(f"{branch} is now {commit[:12]}")
    return commit


def disposable(forge):
    """A throwaway request on its own target branch, for events that cannot be undone (a merge)."""
    build()
    slug = "tmp-" + time.strftime("%Y%m%d%H%M%S", time.gmtime())
    branch, base = f"corpus/pr/{slug}", f"corpus/base/{slug}"
    trunk = git("rev-parse", f"refs/heads/{scenarios.TRUNK}")
    push(forge, [f"{trunk}:refs/heads/{base}", f"{trunk}:refs/heads/{branch}"], force=False)
    add_commit(forge, branch, False)
    info = forge.create(f"qa: disposable request {slug}", branch, base, "Safe to merge or close.", False)
    print(f"{slug}: {forge.url(info['number'])}")


def activity(forge, args):
    if args.action == "disposable":
        return disposable(forge)
    if not args.slug:
        sys.exit(f"{args.action} needs a SLUG")
    if args.action == "merge" and not args.slug.startswith("tmp-"):
        sys.exit("only a disposable request can be merged (`activity disposable`): a merge cannot be undone")
    existing = forge.requests()
    branch = f"corpus/pr/{args.slug}"
    if branch not in existing:
        sys.exit(f"no request for {args.slug}")
    info = existing[branch]
    number = info["number"]
    request = None
    if args.action in ("rerun-ci", "push-more", "force-push", "set-status"):
        request = next((r for r in scenarios.build()[1] if r.slug == args.slug), None)
    if args.action == "rerun-ci" and forge.name == "gitlab":
        if not request:
            sys.exit(f"{args.slug} has no CI definition to run again")
        forge.rerun_ci(request, info["head"])
    elif args.action == "rerun-ci":
        # Two pushes: a temporary commit, then the old head again, so workflows run on the canonical head only.
        build()
        add_commit(forge, branch, False, " [skip ci]")     # only the old head should get runs
        time.sleep(10)
        git(*forge.git_options(), "fetch", "--quiet", forge.git_url, forge.head_ref(number))
        push(forge, [f"{info['head']}:refs/heads/{branch}"])
        print(f"{branch} is back at {info['head'][:12]}")
    elif args.action in ("push-more", "force-push"):
        build()
        commit = add_commit(forge, branch, args.action == "force-push")
        if request:
            forge.wait_head(number, commit)
            forge.sync_ci(request, commit)
    elif args.action == "reply":
        roots = forge.threads(number)
        text = args.value or f"QA reply at {time.strftime('%H:%M:%S', time.gmtime())}"
        if roots:
            forge.reply(number, roots[0], text)
        else:
            forge.comment(number, text)
    elif args.action == "set-status":
        forge.manual_status(request, info["head"], args.value or "pending")
    elif args.action == "merge":
        git(*forge.git_options(), "fetch", "--quiet", forge.git_url, f"refs/heads/{branch}")
        push(forge, [f"{info['head']}:refs/heads/{info['base']}"], force=False)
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


def verify(forge, args):
    _, requests = build()
    only = getattr(args, "only", None)
    problems = forge.verify([r for r in requests if not only or r.slug in only], anchor)
    print("\n".join(problems) or "verify: the merge requests match the definitions")
    if problems:
        sys.exit(3)     # apart from "the run failed": scripts/gitlab_stack.py tells them apart


# ------------------------------------------------------------------------------------------- checks

def check(_args):
    history, requests = build()
    problems = []
    with open(LOCK) as handle:
        if handle.read() != ref_lines(history):
            problems.append("the SHAs differ from refs.lock (run `lock` if the change is intended)")
    workflow = history.refs["refs/heads/corpus/trunk"].text(".github/workflows/corpus-bot.yml")
    problems += [f"features.py: GITLAB key matches no row: {key!r}" for key in unmatched()]
    for r in requests:
        for text in r.bot_review[2:] if r.bot_review else ():
            if text.replace("`", "\\`") not in workflow:
                problems.append(f"{r.slug}: bot_review differs from corpus-bot.yml: {text!r}")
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
    parser.add_argument("--forge", choices=["github", "gitlab"], default="github")
    parser.add_argument("--repo", help="owner/name (GitHub) or group/name (GitLab)")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "check", "lock", "features", "status", "verify"):
        commands.add_parser(name)
    create = commands.add_parser("recreate")
    create.add_argument("--only", nargs="+", metavar="SLUG")
    create.add_argument("--dry-run", action="store_true", help="say what would be done, write nothing")
    create.add_argument("--wait-bot", type=int, default=240, help="seconds to wait for the bot's review")
    restore = commands.add_parser("reset")
    restore.add_argument("slugs", nargs="*")
    act = commands.add_parser("activity")
    act.add_argument("action", choices=["push-more", "force-push", "rerun-ci", "reply", "set-status", "close", "reopen", "disposable", "merge"])
    act.add_argument("slug", nargs="?")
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
        return write_features(args.forge)
    if args.command == "verify" and args.forge != "gitlab":
        sys.exit("verify is for --forge gitlab")
    dry = getattr(args, "dry_run", False)
    try:
        try:
            forge = GitHub(repo_name(args.repo)) if args.forge == "github" else GitLab.from_env(args.repo, BUILD)
        except ForgeError:
            if not dry:
                raise
            forge = None
        {"recreate": recreate, "reset": reset, "activity": activity, "status": status,
         "verify": verify}[args.command](forge, args)
        if args.command == "recreate" and args.forge == "gitlab" and not dry:
            verify(forge, args)
    except ForgeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
