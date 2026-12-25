"""A tiny deterministic git history builder on top of `git fast-import`.

Commits are kept in memory as full snapshots ({path: (mode, bytes)}); only the difference from the
first parent is written. Authors, dates and contents are fixed, so every rebuild gives the same SHAs.
"""

import os
import subprocess
from dataclasses import dataclass, field

FILE, EXEC, LINK = "100644", "100755", "120000"

PEOPLE = {
    "mira": "Mira Castellan <mira@lanternfish.example>",
    "devon": "Devon Okafor-Reyes <devon@lanternfish.example>",
    "priya": "Priya Venkataraman <priya@lanternfish.example>",
    "tomas": "Tomas Lindqvist <tomas@lanternfish.example>",
}


def at(month, day, hour=9, minute=0):
    """Seconds since the epoch for a UTC time in 2026 (the fake project's year)."""
    import datetime

    when = datetime.datetime(2026, month, day, hour, minute, tzinfo=datetime.timezone.utc)
    return int(when.timestamp())


def entry(value, mode=FILE):
    if isinstance(value, tuple):
        return value
    if isinstance(value, str):
        value = value.encode()
    return (mode, value)


@dataclass
class Commit:
    mark: int
    files: dict
    parents: list
    author: str
    when: int
    message: str
    sha: str = field(default="")

    def text(self, path):
        return self.files[path][1].decode()


class History:
    def __init__(self):
        self.commits = []
        self.refs = {}

    def commit(self, parent, author, when, message, edit=None, delete=(), rename=None,
               modes=None, symlink=None, merge=None):
        """A new commit on top of `parent` (a Commit or None).

        edit    {path: str | bytes | callable(old_text) -> str}
        rename  {old: new}, applied before edit (so a renamed file can be edited under its new name)
        symlink {path: target}
        merge   a second parent; its files are taken for paths it changed since the common base
                (the caller passes the resolved result in `edit` for conflicts)
        """
        files = dict(parent.files) if parent else {}
        if merge:
            base = common_base(self.commits, parent, merge)
            for path in set(merge.files) | set(base.files):
                theirs, was = merge.files.get(path), base.files.get(path)
                if theirs != was:
                    if theirs is None:
                        files.pop(path, None)
                    else:
                        files[path] = theirs
        for old, new in (rename or {}).items():
            files[new] = files.pop(old)
        for path in delete:
            del files[path]
        for path, value in (edit or {}).items():
            if callable(value):
                mode, data = files[path]
                value = (mode, value(data.decode()).encode())
            files[path] = entry(value, files[path][0] if path in files else FILE)
        for path, mode in (modes or {}).items():
            files[path] = (mode, files[path][1])
        for path, target in (symlink or {}).items():
            files[path] = (LINK, target.encode())
        parents = [p for p in (parent, merge) if p]
        commit = Commit(len(self.commits) + 1, files, parents, PEOPLE.get(author, author), when, message)
        self.commits.append(commit)
        return commit

    def ref(self, name, commit):
        self.refs[name] = commit

    def stream(self):
        out = []
        for c in self.commits:
            out.append(f"commit refs/build/all\nmark :{c.mark}\n".encode())
            out.append(f"author {c.author} {c.when} +0000\n".encode())
            out.append(f"committer {c.author} {c.when} +0000\n".encode())
            message = c.message.encode()
            out.append(b"data %d\n%s\n" % (len(message), message))
            if c.parents:
                out.append(f"from :{c.parents[0].mark}\n".encode())
            for parent in c.parents[1:]:
                out.append(f"merge :{parent.mark}\n".encode())
            before = c.parents[0].files if c.parents else {}
            if not c.parents:
                out.append(b"deleteall\n")
            for path in sorted(set(before) - set(c.files)):
                out.append(f"D {path}\n".encode())
            for path in sorted(c.files):
                if before.get(path) != c.files[path]:
                    mode, data = c.files[path]
                    out.append(f"M {mode} inline {path}\n".encode())
                    out.append(b"data %d\n%s\n" % (len(data), data))
            out.append(b"\n")
        for name, commit in sorted(self.refs.items()):
            out.append(f"reset {name}\nfrom :{commit.mark}\n\n".encode())
        return b"".join(out)

    def write(self, directory):
        """Creates (or refreshes) a bare repository with every ref, and fills in the SHAs."""
        if not os.path.isdir(directory):
            subprocess.run(["git", "init", "--quiet", "--bare", directory], check=True)
        marks = os.path.join(os.path.abspath(directory), "corpus-marks")
        subprocess.run(
            ["git", "-C", directory, "fast-import", "--quiet", "--force", f"--export-marks={marks}"],
            input=self.stream(), check=True,
        )
        with open(marks) as handle:
            shas = dict(line.split() for line in handle)
        for c in self.commits:
            c.sha = shas[f":{c.mark}"]


def ancestors(commit):
    seen, todo = {}, [commit]
    while todo:
        c = todo.pop()
        if c.mark not in seen:
            seen[c.mark] = c
            todo.extend(c.parents)
    return seen


def common_base(_commits, a, b):
    shared = set(ancestors(a)) & set(ancestors(b))
    return ancestors(a)[max(shared)]
