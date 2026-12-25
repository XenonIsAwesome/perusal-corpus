"""The GitLab side: the same methods as `forge.GitHub`, on the REST API with only the standard library.

Environment: GITLAB_TOKEN (scope `api`), GITLAB_PROJECT (group/name), GITLAB_URL (https://gitlab.com),
GITLAB_BOT_TOKEN (optional, the second reviewer). GITLAB.md says what each needs.
"""

import hashlib
import http.client
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

from .forge import ForgeError, credential_options, plain

# GitHub reaction names, as scenarios.py uses them, to GitLab award emoji names.
EMOJI = {"+1": "thumbsup", "-1": "thumbsdown", "laugh": "laughing", "confused": "confused", "heart": "heart",
         "hooray": "tada", "rocket": "rocket", "eyes": "eyes"}
TERMINAL = ("success", "failed", "canceled", "skipped")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would hand the token to another address and turn a write into a read."""

    def redirect_request(self, *args):
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def quote(text):
    return urllib.parse.quote(text, safe="")


def pipeline_state(states):
    """What GitLab shows for a pipeline made of these commit statuses."""
    states = set(states)
    if not states:
        return None
    for only in ("success", "pending"):
        if states == {only}:
            return only
    if states & {"running", "pending"}:
        return "running"
    return "failed" if "failed" in states else "canceled" if "canceled" in states else "success"


class GitLab:
    name = "gitlab"

    def __init__(self, project, token, url="https://gitlab.com", bot_token=None, build_dir=None):
        self.repo = project.strip("/")
        self.host = url.rstrip("/")
        self.token = token
        self.bot_token = bot_token
        self.build_dir = build_dir
        self.web = f"{self.host}/{self.repo}"
        self.git_url = f"{self.web}.git"
        self.base = f"/projects/{quote(self.repo)}"
        self._me = None

    @classmethod
    def from_env(cls, project, build_dir):
        token = os.environ.get("GITLAB_TOKEN")
        project = project or os.environ.get("GITLAB_PROJECT")
        if not token or not project:
            raise ForgeError("set GITLAB_TOKEN (scope: api) and GITLAB_PROJECT (group/name); see GITLAB.md")
        url = os.environ.get("GITLAB_URL") or "https://gitlab.com"
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ForgeError(f"GITLAB_URL must be https ({url}): the token would be sent in clear text")
        return cls(project, token, url,
                   os.environ.get("GITLAB_BOT_TOKEN"), build_dir)

    def url(self, number):
        return f"{self.web}/-/merge_requests/{number}"

    def head_ref(self, number):
        return f"refs/merge-requests/{number}/head"

    def git_options(self):
        return credential_options("oauth2", "$GITLAB_TOKEN")

    # ---- HTTP

    def api(self, method, path, data=None, token=None, attempts=5):
        request = urllib.request.Request(
            f"{self.host}/api/v4{path}", method=method,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"PRIVATE-TOKEN": token or self.token, "Content-Type": "application/json",
                     "User-Agent": "perusal-corpus"})
        for attempt in range(attempts):
            try:
                with OPEN(request, timeout=120) as response:
                    text = response.read()
                    return json.loads(text) if text else None
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")[:600]
                if 300 <= error.code < 400:
                    detail = f"redirected to {error.headers.get('Location')}; set GITLAB_URL to the final address"
                # A 429 was not processed, so any call may be repeated; a gateway error may have been.
                if attempt + 1 < attempts and (error.code == 429 or method == "GET" and error.code in (502, 503, 504)):
                    time.sleep(int(error.headers.get("Retry-After") or 5 * (attempt + 1)))
                    continue
                failure = ForgeError(f"{method} {path}: HTTP {error.code}: {detail}")
                failure.status = error.code
                raise failure
            except (OSError, http.client.HTTPException) as error:     # URLError, timeouts, dropped connections
                if attempt + 1 < attempts and method == "GET":
                    time.sleep(5 * (attempt + 1))
                    continue
                raise ForgeError(f"{method} {path}: {getattr(error, 'reason', error)}")

    def find(self, path):
        """The object, or None if it is not there."""
        try:
            return self.api("GET", path)
        except ForgeError as error:
            if getattr(error, "status", None) == 404:
                return None
            raise

    def pages(self, path):
        found, page = [], 1
        joiner = "&" if "?" in path else "?"
        while True:
            batch = self.api("GET", f"{path}{joiner}per_page=100&page={page}")
            found += batch
            if len(batch) < 100:
                return found
            page += 1

    def me(self):
        if self._me is None:
            self._me = self.api("GET", "/user")
        return self._me

    def mr(self, number):
        return self.api("GET", f"{self.base}/merge_requests/{number}")

    # ---- the project

    def prepare(self, root):
        """Creates the project if it is missing, gives it a `main` with this tooling, and quietens it."""
        project = self.find(self.base)
        if project is None:
            namespace, _, path = self.repo.rpartition("/")
            data = {"name": path, "path": path, "visibility": "private", "initialize_with_readme": False}
            if namespace.lower() != self.me()["username"].lower():
                data["namespace_id"] = self.api("GET", f"/namespaces/{quote(namespace)}")["id"]
            project = self.api("POST", "/projects", data)
            print(f"created private project {project['path_with_namespace']}")
        # Auto DevOps would add its own pipelines next to the statuses that stand for CI here.
        self.api("PUT", self.base, {"auto_devops_enabled": False, "remove_source_branch_after_merge": False})
        # `main` goes first: the first branch pushed to an empty project becomes its protected default.
        if self.find(f"{self.base}/repository/branches/main") is None:
            # The published tooling, not whatever branch happens to be checked out.
            known = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "--quiet", "origin/main"],
                                   capture_output=True)
            source = "origin/main" if known.returncode == 0 else "HEAD"
            done = subprocess.run(["git", "-C", root, *self.git_options(), "push", "--quiet", self.git_url,
                                   f"{source}:refs/heads/main"], capture_output=True, text=True)
            if done.returncode:
                raise ForgeError(f"cannot push main (is the clone shallow?): {done.stderr.strip()[:600]}")
            self.api("PUT", self.base, {"default_branch": "main"})

    # ---- requests

    def requests(self):
        """{source branch: request}. An open one wins over closed ones, then the newest."""
        found = {}
        for mr in self.pages(f"{self.base}/merge_requests?state=all"):
            branch = mr["source_branch"]
            rank = (mr["state"] == "opened", mr["iid"])
            if branch not in found or rank > found[branch][0]:
                found[branch] = (rank, self.info(mr))
        return {branch: info for branch, (_, info) in found.items()}

    def info(self, mr):
        return {"number": mr["iid"], "state": "open" if mr["state"] == "opened" else "closed",
                "merged": mr["state"] == "merged", "head": mr["sha"], "base": mr["target_branch"]}

    def create(self, title, head, base, body, draft):
        data = {"source_branch": head, "target_branch": base, "description": body,
                "title": f"Draft: {title}" if draft else title, "remove_source_branch": False, "squash": False}
        deadline = time.time() + 300
        while True:
            try:
                return self.info(self.api("POST", f"{self.base}/merge_requests", data))
            except ForgeError as error:
                # A just-pushed branch is taken in by GitLab in the background.
                if "does not exist" not in str(error) or time.time() > deadline:
                    raise
                time.sleep(3)

    def close(self, number):
        self.api("PUT", f"{self.base}/merge_requests/{number}", {"state_event": "close"})

    def reopen(self, number):
        self.api("PUT", f"{self.base}/merge_requests/{number}", {"state_event": "reopen"})

    def label(self, number, labels):
        self.api("PUT", f"{self.base}/merge_requests/{number}", {"add_labels": ",".join(labels)})

    def assign_me(self, number):
        self.api("PUT", f"{self.base}/merge_requests/{number}", {"assignee_ids": [self.me()["id"]]})

    def wait_head(self, number, sha, timeout=900):
        """GitLab builds the diff of a request in the background; comments need it."""
        deadline = time.time() + timeout
        while True:
            mr = self.mr(number)
            if mr.get("sha") == sha and (mr.get("diff_refs") or {}).get("head_sha") == sha:
                return
            if time.time() > deadline:
                raise ForgeError(f"!{number}: GitLab has not prepared the diff of {sha[:12]} (is Sidekiq running?)")
            time.sleep(2)

    def wait_merged(self, number, timeout=300):
        deadline = time.time() + timeout
        while self.mr(number)["state"] != "merged":
            if time.time() > deadline:
                print(f"  warning: !{number} is not marked merged yet; run `verify` later")
                return
            time.sleep(2)

    def wait_pipeline(self, number, request, timeout=300):
        """GitLab attaches the pipeline in the background, and stops doing so once a request is closed."""
        deadline = time.time() + timeout
        while request.ci and not self.mr(number).get("head_pipeline"):
            if time.time() > deadline:
                print(f"  warning: !{number} has no pipeline yet (is Sidekiq running?)")
                return
            time.sleep(2)

    def repair_closed(self, number, request):
        """A request closed before its pipeline was attached gets it by being open for a moment."""
        if request.ci and not self.mr(number).get("head_pipeline"):
            self.reopen(number)
            self.wait_pipeline(number, request)
            self.close(number)
            print(f"!{number} {request.slug}: reopened and closed again to attach its pipeline")

    # ---- discussion

    def conversation(self, number):
        notes = self.pages(f"{self.base}/merge_requests/{number}/notes?sort=asc")
        return [note for note in notes if not note.get("system") and note.get("type") != "DiffNote"]

    def comment(self, number, body, token=None):
        self.api("POST", f"{self.base}/merge_requests/{number}/notes", {"body": body}, token)

    def discussions(self, number):
        """Threads that can be replied to, without GitLab's system notes and plain comments."""
        for discussion in self.pages(f"{self.base}/merge_requests/{number}/discussions"):
            notes = [n for n in discussion["notes"] if not n.get("system")]
            if notes and not discussion.get("individual_note"):
                yield discussion["id"], notes

    def threads(self, number):
        return [{"id": thread, "note": notes[0]["id"], "body": plain(notes[0]["body"]),
                 "bot": plain(notes[0]["body"]).startswith("bot:"),
                 "replies": {plain(n["body"]) for n in notes[1:]}}
                for thread, notes in self.discussions(number)]

    def thread_body(self, thread, line, start):
        """A suggestion block covers the commented range on GitHub; GitLab says how far above it reaches."""
        if thread.start and line != start:
            return thread.body.replace("```suggestion\n", f"```suggestion:-{line - start}+0\n")
        return thread.body

    def diff_lines(self, base, head, path, old_path=None):
        """(old path, new path, rows); a row is (old number, new number, kind) counted as GitLab counts."""
        def git(*args):
            return subprocess.run(["git", "-C", self.build_dir, *args], capture_output=True, check=True).stdout

        names = git("diff", "--name-status", "-M", "-z", base, head).decode().split("\0")
        old, new, index = old_path or path, path, 0
        while index < len(names) - 1:
            if names[index].startswith(("R", "C")):
                before, after = names[index + 1], names[index + 2]
                if path in (before, after):
                    old, new = before, after
                index += 3
            else:
                index += 2
        text = git("diff", "-M", "--unified=10000000", base, head, "--", *{old, new}).decode(errors="replace")
        rows, o, n, inside = [], 0, 0, False
        for line in text.split("\n"):
            hunk = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", line)
            if hunk:
                o, n, inside = max(int(hunk[1]), 1), max(int(hunk[2]), 1), True
            elif not inside or not line or line.startswith("\\"):
                continue
            elif line[0] == " ":
                rows.append((o, n, "ctx"))
                o, n = o + 1, n + 1
            elif line[0] == "-":
                rows.append((o, n, "old"))
                o += 1
            elif line[0] == "+":
                rows.append((o, n, "new"))
                n += 1
        return old, new, rows

    def position(self, refs, path, line=None, side="RIGHT", start=None, old_path=None):
        old, new, rows = self.diff_lines(refs["base_sha"], refs["head_sha"], path, old_path)
        position = {"position_type": "text" if line else "file", "old_path": old, "new_path": new,
                    **{key: refs[key] for key in ("base_sha", "start_sha", "head_sha")}}
        if not line:
            return position
        column, gone = (1, "old") if side == "RIGHT" else (0, "new")

        def row(number):
            for candidate in rows:
                if candidate[column] == number and candidate[2] != gone:
                    return candidate
            raise ForgeError(f"{path}:{number} is not in the diff")

        def end(number):
            o, n, kind = row(number)
            code = f"{hashlib.sha1(new.encode()).hexdigest()}_{o}_{n}"
            return {"line_code": code, "type": kind if kind != "ctx" else "new" if side == "RIGHT" else "old"}

        o, n, kind = row(line)
        if kind != "new":
            position["old_line"] = o
        if kind != "old":
            position["new_line"] = n
        if start and start != line:
            position["line_range"] = {"start": end(start), "end": end(line)}
        return position

    def discussion(self, number, body, position, token=None):
        mr = f"{self.base}/merge_requests/{number}/discussions"
        return self.api("POST", mr, {"body": body, "position": position}, token)

    def start_thread(self, number, request, thread, line, side, start):
        body = self.thread_body(thread, line, start)
        refs = self.mr(number)["diff_refs"]
        position = self.position(refs, thread.path, line, side, start, thread.old_path)
        made = self.discussion(number, body, position)
        return {"id": made["id"], "note": made["notes"][0]["id"], "body": body, "bot": False, "replies": set()}

    def bot_review(self, number, request):
        """There is no GitHub Actions bot here, so the second reviewer is posted directly."""
        if not request.bot_review:
            return
        path, at, summary, body = request.bot_review
        token = self.bot_token or self.token
        if summary not in {plain(n["body"]) for n in self.conversation(number)}:
            self.comment(number, summary, token)
        if body not in {root["body"] for root in self.threads(number)}:
            text = request.head.text(path).splitlines()
            line = next(i for i, content in enumerate(text, 1) if at in content)
            self.discussion(number, body, self.position(self.mr(number)["diff_refs"], path, line), token)

    def reply(self, number, root, body):
        self.api("POST", f"{self.base}/merge_requests/{number}/discussions/{root['id']}/notes", {"body": body})

    def react(self, number, root, emoji):
        path = f"{self.base}/merge_requests/{number}/notes/{root['note']}/award_emoji"
        name = EMOJI[emoji]
        mine = [a for a in self.pages(path) if a["user"]["id"] == self.me()["id"]]
        if name not in {a["name"] for a in mine}:
            self.api("POST", path, {"name": name})

    def resolve(self, number, root):
        self.api("PUT", f"{self.base}/merge_requests/{number}/discussions/{root['id']}?resolved=true")

    # ---- CI: commit statuses, which GitLab gathers into an external pipeline of the request

    def statuses(self, sha):
        """{name: the newest status}"""
        found = {}
        for status in sorted(self.pages(f"{self.base}/repository/commits/{sha}/statuses"), key=lambda s: s["id"]):
            found[status["name"]] = status["status"]
        return found

    def checks(self, sha):
        return list(self.statuses(sha).items())

    def set_status(self, sha, state, context, description="", ref=None):
        data = {"state": state, "name": context, "description": description}
        if ref:
            data["ref"] = ref
        try:
            self.api("POST", f"{self.base}/statuses/{sha}", data)
        except ForgeError as error:
            if "Cannot transition status" not in str(error):     # already in that state
                raise

    def put_status(self, request, sha, name, state, now):
        """`now` is the current state. A live status cannot go back to pending without being canceled first."""
        if now == "running" and state == "pending":
            self.set_status(sha, "canceled", name, ref=request.branch)
        self.set_status(sha, state, name, "set by corpus.py", request.branch)

    def sync_ci(self, request, sha):
        if not sha:
            return
        if not request.ci:
            self.drop_pipelines(request, sha)
            return
        now = self.statuses(sha)
        if self.stuck(request, sha, now):
            now = {}
        for name, state in request.ci:
            if now.get(name) != state:
                self.put_status(request, sha, name, state, now.get(name))

    def stuck(self, request, sha, now):
        """A pipeline that has had a finished status shows "running", never "pending" again, so it is
        removed and made anew. Removing needs the Owner role."""
        if not now or {state for _, state in request.ci} != {"pending"}:
            return False
        return self.drop_pipelines(request, sha, keep="pending")

    def drop_pipelines(self, request, sha, keep=None):
        """Removes the statuses' pipelines of a commit (needs Owner); True if any went."""
        path = f"{self.base}/pipelines"
        stale = [p for p in self.pages(f"{path}?sha={sha}&source=external") if p["status"] != keep]
        for pipeline in stale:
            try:
                self.api("DELETE", f"{path}/{pipeline['id']}")
            except ForgeError as error:
                print(f"  warning: {request.slug}: its pipeline cannot be restored (needs Owner): {error}")
                return False
        return bool(stale)

    def restore_state(self, request, info):
        """Undoes `activity close` and `reopen`; a merge cannot be undone."""
        if info["merged"]:
            return
        if request.then == "close" and info["state"] == "open":
            self.wait_pipeline(info["number"], request)
            self.close(info["number"])
            info["state"] = "closed"
        elif request.then != "close" and info["state"] == "closed":
            self.reopen(info["number"])
            info["state"] = "open"

    def rerun_ci(self, request, sha):
        """Every status goes round again: what a tester watching the request sees as CI running again."""
        now = self.statuses(sha)
        if self.stuck(request, sha, now):
            now = {}
        for name, state in request.ci:
            if state in TERMINAL:
                self.set_status(sha, "running", name, ref=request.branch)
                self.put_status(request, sha, name, state, "running")
            else:
                if now.get(name) not in TERMINAL:
                    self.set_status(sha, "canceled", name, ref=request.branch)
                self.put_status(request, sha, name, state, "canceled")

    def manual_status(self, request, sha, state):
        """Moves the request's own statuses, so that the pipeline as a whole ends up in `state`."""
        state = {"failure": "failed", "error": "failed"}.get(state, state)
        now = self.statuses(sha)
        names = [name for name, _ in request.ci] if request and request.ci else ["corpus/manual"]
        for name in names:
            if now.get(name) != state:
                ref = request.branch if request else None
                if now.get(name) == "running" and state == "pending":
                    self.set_status(sha, "canceled", name, ref=ref)
                self.set_status(sha, state, name, "set by corpus.py", ref)

    # ---- verification

    def problems(self, request, info, anchor):
        number = info["number"]
        mr = self.mr(number)
        found = []

        def expect(what, got, wanted):
            if got != wanted:
                found.append(f"!{number} {request.slug}: {what} is {got!r}, expected {wanted!r}")

        head = request.final if request.then in ("advance", "force") else request.head
        expect("state", mr["state"], {"merge": "merged", "ff": "merged", "close": "closed"}.get(request.then, "opened"))
        expect("head", mr["sha"], head.sha)
        expect("draft", mr.get("draft"), request.draft)
        expect("missing labels", sorted(set(request.labels) - set(mr["labels"])), [])
        if request.assign_me:
            expect("assignee", [a["username"] for a in mr.get("assignees") or []], [self.me()["username"]])
        if mr["state"] == "opened":
            expect("conflict", mr.get("has_conflicts"), request.slug == "conflict")
        expect("pipeline", (mr.get("head_pipeline") or {}).get("status"),
               pipeline_state(state for _, state in request.ci))
        said = {plain(n["body"]) for n in self.conversation(number)}
        wanted = list(request.conversation) + ([request.bot_review[2]] if request.bot_review else [])
        expect("missing comments", [body for body in wanted if body not in said], [])

        threads = {plain(notes[0]["body"]): notes for _, notes in self.discussions(number)}
        for thread in request.threads:
            line, start, side = anchor(request, thread)
            notes = threads.get(self.thread_body(thread, line, start))
            label = f"thread on {thread.path}"
            if notes is None:
                found.append(f"!{number} {request.slug}: {label} is missing")
                continue
            position = notes[0].get("position") or {}
            expect(f"{label}: diff position", position.get("position_type"), "file" if thread.file_level else "text")
            # After new commits GitLab moves the position to the new diff, so lines are compared only before.
            if line and request.then not in ("advance", "force"):
                expect(f"{label}: line", position.get("new_line" if side == "RIGHT" else "old_line"), line)
            expect(f"{label}: missing replies",
                   [r for r in thread.replies if r not in {plain(n["body"]) for n in notes[1:]}], [])
            expect(f"{label}: resolved", bool(notes[0].get("resolved")), thread.resolve)
            if thread.reactions:
                path = f"{self.base}/merge_requests/{number}/notes/{notes[0]['id']}/award_emoji"
                expect(f"{label}: missing reactions",
                       sorted({EMOJI[e] for e in thread.reactions} - {a["name"] for a in self.pages(path)}), [])
        if request.bot_review:
            bot = threads.get(request.bot_review[3])
            if bot is None:
                found.append(f"!{number} {request.slug}: the bot's thread is missing")
            elif request.bot_thread_reply not in {plain(n["body"]) for n in bot[1:]}:
                found.append(f"!{number} {request.slug}: the reply to the bot is missing")
        return found

    def verify(self, requests, anchor, timeout=300):
        """What differs between the project and the definitions, after giving GitLab time to catch up."""
        deadline = time.time() + timeout
        while True:
            existing = self.requests()
            found = []
            for request in requests:
                info = existing.get(request.branch)
                if info is None:
                    found.append(f"{request.slug}: no merge request")
                else:
                    found += self.problems(request, info, anchor)
            if not found or time.time() > deadline:
                return found
            time.sleep(10)
