"""The host side. `GitHub` is the only forge today; a GitLab class with the same methods comes next.

All calls go through `gh api`, so the token comes from GH_TOKEN / GITHUB_TOKEN (or `gh auth login`).
"""

import json
import subprocess
import time


class ForgeError(RuntimeError):
    pass


class GitHub:
    name = "github"

    def __init__(self, repo):
        self.repo = repo
        self.web = f"https://github.com/{repo}"
        self.git_url = f"https://github.com/{repo}.git"

    def url(self, number):
        return f"{self.web}/pull/{number}"

    def api(self, method, path, data=None, attempts=5):
        command = ["gh", "api", "--method", method, path]
        if data is not None:
            command += ["--input", "-"]
        for attempt in range(attempts):
            done = subprocess.run(command, input=json.dumps(data) if data is not None else None,
                                  capture_output=True, text=True)
            if done.returncode == 0:
                return json.loads(done.stdout) if done.stdout.strip() else None
            text = done.stderr + done.stdout
            if "rate limit" not in text.lower() and "HTTP 502" not in text:
                break
            time.sleep(30 * (attempt + 1))
        raise ForgeError(f"{method} {path}: {text.strip()[:600]}")

    def pages(self, path):
        found, page = [], 1
        joiner = "&" if "?" in path else "?"
        while True:
            batch = self.api("GET", f"{path}{joiner}per_page=100&page={page}")
            found += batch
            if len(batch) < 100:
                return found
            page += 1

    # ---- requests

    def requests(self):
        """{head branch: request}. An open one wins over closed ones, then the newest."""
        found = {}
        for pr in self.pages(f"repos/{self.repo}/pulls?state=all"):
            branch = pr["head"]["ref"]
            rank = (pr["state"] == "open", pr["number"])
            if branch not in found or rank > found[branch][0]:
                found[branch] = (rank, {
                    "number": pr["number"], "state": pr["state"], "merged": bool(pr.get("merged_at")),
                    "head": pr["head"]["sha"], "base": pr["base"]["ref"],
                })
        return {branch: info for branch, (_, info) in found.items()}

    def create(self, title, head, base, body, draft):
        pr = self.api("POST", f"repos/{self.repo}/pulls",
                      {"title": title, "head": head, "base": base, "body": body, "draft": draft})
        time.sleep(2)  # GitHub's secondary limit on creating content
        return {"number": pr["number"], "state": "open", "merged": False, "head": pr["head"]["sha"], "base": base}

    def close(self, number):
        self.api("PATCH", f"repos/{self.repo}/pulls/{number}", {"state": "closed"})

    def reopen(self, number):
        self.api("PATCH", f"repos/{self.repo}/pulls/{number}", {"state": "open"})

    def label(self, number, labels):
        self.api("POST", f"repos/{self.repo}/issues/{number}/labels", {"labels": labels})

    def assign_me(self, number):
        me = self.api("GET", "user")["login"]
        self.api("POST", f"repos/{self.repo}/issues/{number}/assignees", {"assignees": [me]})

    # ---- discussion

    def conversation(self, number):
        return self.pages(f"repos/{self.repo}/issues/{number}/comments")

    def comment(self, number, body):
        self.api("POST", f"repos/{self.repo}/issues/{number}/comments", {"body": body})
        time.sleep(1)

    def inline_comments(self, number):
        return self.pages(f"repos/{self.repo}/pulls/{number}/comments")

    def inline(self, number, commit, path, body, line=None, side="RIGHT", start_line=None):
        data = {"commit_id": commit, "path": path, "body": body}
        if line is None:
            data["subject_type"] = "file"
        else:
            data.update(line=line, side=side)
            if start_line and start_line != line:
                data.update(start_line=start_line, start_side=side)
        comment = self.api("POST", f"repos/{self.repo}/pulls/{number}/comments", data)
        time.sleep(1)
        return comment

    def reply(self, number, comment_id, body):
        self.api("POST", f"repos/{self.repo}/pulls/{number}/comments/{comment_id}/replies", {"body": body})
        time.sleep(1)

    def react(self, comment_id, emoji):
        self.api("POST", f"repos/{self.repo}/pulls/comments/{comment_id}/reactions", {"content": emoji})

    def resolve(self, number, comment_id):
        """Marks the thread that starts with `comment_id` resolved (GraphQL only on github.com)."""
        owner, name = self.repo.split("/")
        query = ("query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){pullRequest(number:$p){"
                 "reviewThreads(first:100){nodes{id isResolved comments(first:1){nodes{databaseId}}}}}}}")
        try:
            data = self.api("POST", "graphql", {"query": query, "variables": {"o": owner, "n": name, "p": number}})
            for thread in data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]:
                if thread["comments"]["nodes"][0]["databaseId"] == comment_id and not thread["isResolved"]:
                    mutation = "mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{id}}}"
                    self.api("POST", "graphql", {"query": mutation, "variables": {"t": thread["id"]}})
            return
        except ForgeError as graphql_error:
            # Some sandboxes refuse GraphQL but offer a REST route for this one operation.
            try:
                self.api("POST", f"repos/{self.repo}/pulls/{number}/ccr/comments/{comment_id}/resolve")
            except ForgeError:
                raise graphql_error

    # ---- CI

    def set_status(self, sha, state, context, description=""):
        self.api("POST", f"repos/{self.repo}/statuses/{sha}",
                 {"state": state, "context": context, "description": description})

    def checks(self, sha):
        runs = self.api("GET", f"repos/{self.repo}/commits/{sha}/check-runs?per_page=100")["check_runs"]
        statuses = self.api("GET", f"repos/{self.repo}/commits/{sha}/status")["statuses"]
        return ([(r["name"], r["conclusion"] or r["status"]) for r in runs]
                + [(s["context"], s["state"]) for s in statuses])
