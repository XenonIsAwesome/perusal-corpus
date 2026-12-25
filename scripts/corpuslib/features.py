"""Which Perusal feature or QA workflow each request exercises. Renders FEATURES.md."""

# (feature, how to check it, request slugs). "any" means any request will do.
AREAS = {
    "Opening and finding reviews": [
        ("Open by URL, short form (`github.com/o/r#N`), saved review `#N`, `@last`", "`review open`, Home URL tab", ["small-fix"]),
        ("Local branch review (`path:branch`, `:branch`, `.`, `--base`)", "clone the corpus, `review open .:corpus/pr/multi-commit --base corpus/trunk`", ["multi-commit"]),
        ("`review open` options `--head`, `--no-fetch`, `--dry-run`, offline", "pin an older head, then go offline", ["new-commits"]),
        ("My reviews list and its filters (author, assignee, label, state, search qualifiers)", "`label:needs-review`, `is:draft`, `state:merged`, free text `kingfisher`", ["draft-overview", "merged", "closed", "small-fix"]),
        ("Recent list: states Open / Merged / Closed, rename, pin, discard, expire", "open these, then look at Recent", ["small-fix", "merged", "closed"]),
        ("Browse a repository, `mr list|show|find|url|open`, `--role`, `--draft`", "`mr list github.com/OWNER/REPO --role any --state all`; `mr find` from a checked-out head branch", ["draft-overview", "merged", "closed"]),
        ("`mr request-review`, request-review button", "`--dry-run` (needs a second account to really send)", ["small-fix"]),
        ("Deep links `perusal://`, `gui open|refresh`, browser extension button", "on the request page", ["any"]),
    ],
    "Overview and metadata": [
        ("Overview tab: title, state, branches, Markdown description, labels, assignee", "table, code block, link, quote render", ["draft-overview"]),
        ("General conversation (comments not tied to a line), find (Ctrl+F) in overview", "search `kingfisher`", ["draft-overview", "threads"]),
        ("Draft, merged and closed requests", "state badge; submit on a closed one explains the error", ["draft-overview", "merged", "merged-ff", "closed"]),
    ],
    "Files, filter, sort, batches": [
        ("10,000-file review: open time, cached index, list and tree, go to file (Ctrl+Shift+P)", "`files summary`, `--count` = 10000", ["huge"]),
        ("Filter language: fields, `content ~`, aggregates, `top()`; `filter check/test/suggest`", "`content ~ \"TODO\"`, `top(10, changed)`, `status == \"renamed\"`", ["huge", "filters"]),
        ("Sort tiers, presets (global and project)", "`changed desc, path asc`", ["huge", "filters"]),
        ("Noisy and generated files collapsed; `--exclude-noisy`", "lockfiles, `vendor/`, `dist/`, minified, map, >1 MB, >5,000 changed lines", ["filters", "large-files", "huge"]),
        ("Whitespace-only files, hide-whitespace toggle, `whitespace`/`meaningful`", "`tracker.py` and `rates.py` in filters; about 100 files in huge", ["filters", "huge"]),
        ("Grouping rules, batches, panes and pane layouts; custom rule", "built-in pairs; add the Go rule from `guide files`", ["grouping"]),
        ("Manual groups (Review together), viewed marks, progress, `batch next|back|walk`", "group two shards; mark and unmark", ["grouping", "huge"]),
        ("`viewed mark --sync`: viewed marks sent to GitHub", "mark files, then check the Viewed boxes on the web page (`reset` does not untick them)", ["grouping"]),
        ("Tree view with compressed single-child folders", "`packaging/linux/usr/share/...`", ["edge-files", "huge"]),
    ],
    "Diff": [
        ("Smallest diff, unified and split, word highlights, `--words`, `--context`, `--full`", "", ["small-fix"]),
        ("Syntax highlighting per language (and lexical fallback, unknown)", "including a block comment and multi-line string", ["languages"]),
        ("Very large file: 50,000 lines, `--max-lines` truncation, `cat --lines`, scroll speed", "", ["large-files"]),
        ("Files over 5 MB are placeholders; very long lines, horizontal scroll and zoom", "`data/events.csv`, `data/index.json`, `config/long-line.txt`", ["large-files", "edge-files"]),
        ("Renames: pure, with edits, case-only, binary, picture; old side under the old name", "`cat --at base`", ["renames", "huge"]),
        ("Added and deleted files (single column)", "", ["old-side", "binary-images"]),
        ("Binary files and pictures Before/After (PNG, JPEG, GIF, WebP, BMP, TIFF, ICO, SVG; over 8 MB stays a note)", "`assets/formats/`, `assets/poster.png`", ["binary-images", "renames"]),
        ("Symlinks, mode changes, empty file, CRLF, no newline at end, unicode and spaced paths", "", ["edge-files"]),
        ("Rendered Markdown diff, `m` toggle, commenting on blocks (also removed ones)", "", ["markdown"]),
        ("`search` on new, old and both sides, `--whole-files`", "`search unwrap`, `search formatWeight --side old`", ["filters", "old-side"]),
    ],
    "Commits and new heads": [
        ("Commit graph, several authors, merge commit, generated avatars, commit and range scope", "`commits list|files|scope`, `diff --range`", ["multi-commit"]),
        ("Branch behind/merged with its target: merge-base, target context commits", "", ["multi-commit"]),
        ("New commits: banner, `review check|update`, drafts move, viewed marks dropped", "`review open --head <first commit>`, draft, mark viewed, `review update`; or `activity push-more`", ["new-commits"]),
        ("Force-push detection, lost drafts, `comment relocate`, outdated threads", "open the old head (`--head`, see PR timeline) or run `activity force-push` with a draft open", ["force-push"]),
        ("`watch`, desktop notifications (commits, force-push, checks, threads, close, reopen)", "`watch --jsonl`, then use `activity ...`", ["new-commits", "force-push", "closed"]),
        ("Merge event and notification while watching", "`activity disposable`, `watch` it, then `activity merge tmp-...`", ["any"]),
    ],
    "Comments and threads": [
        ("Draft comments: single, range, general, suggestion; edit, delete, import, export", "", ["threads", "old-side"]),
        ("Comments on removed lines (old side), deleted files, renamed files", "`comment add --old`", ["old-side", "renames", "markdown"]),
        ("Lines outside the diff fold into the summary", "`comment add` far from any hunk, then `submit --dry-run`", ["large-files"]),
        ("Existing threads: replies, resolved (collapsed), multi-line, file-level, old side, suggestion", "`thread list --state all`, `--unresolved`, `--author`", ["threads", "merged"]),
        ("Reactions, edit/delete your own only (bot comments are refused)", "`thread react/edit/delete`", ["threads"]),
        ("`thread reply|resolve|unresolve`, `comment publish`, publish-instantly", "`--dry-run` first", ["threads"]),
        ("`comments` / `unresolved` filter fields, gutter icons", "`unresolved > 0`", ["threads"]),
        ("Outdated threads", "comments made before the new commits", ["new-commits", "force-push"]),
    ],
    "Submit": [
        ("`submit --dry-run`, preflight, progress warning, keep drafts, quit prompt", "", ["small-fix"]),
        ("Own request: approve and request-changes are refused by GitHub", "`submit --verdict approve`", ["small-fix"]),
        ("`head_moved` refusal", "open with `--head` of an older commit, then submit", ["new-commits"]),
        ("A review from someone else with \"changes requested\"", "the bot's review", ["threads"]),
    ],
    "CI": [
        ("success (check runs and a commit status), skipped job listed as none", "`ci status`", ["small-fix"]),
        ("failed", "`ci wait` exits 10", ["ci-failing"]),
        ("pending forever", "`ci wait --timeout 1m` exits 11", ["ci-pending"]),
        ("running (40 minutes after each push)", "`activity push-more ci-running`, then `ci wait`", ["ci-running"]),
        ("canceled", "", ["ci-canceled"]),
        ("no checks at all", "", ["ci-none", "conflict"]),
    ],
    "Merge state": [
        ("Merge conflict with the target branch", "request is not mergeable", ["conflict"]),
        ("Merged by merge commit / by fast-forward", "", ["merged", "merged-ff"]),
        ("Closed without merging; reopen", "`activity reopen closed`", ["closed"]),
    ],
    "AI, agents, automation": [
        ("AI review, Ask AI, AI drafts with severity, `--replace`, `--dedupe`", "expected findings: SQL injection, race, off-by-one, busy loop, swallowed error", ["ai-review"]),
        ("The diff cannot instruct the agent", "the summary must not contain PERSUADED; nothing is approved", ["ai-review"]),
        ("`ai` refusal inside a snapshot; a tracked `.perusal-snapshot` does not disable `ai`", "", ["edge-files", "ai-review"]),
        ("AI generate filter / sort / rule", "\"big unviewed Rust files\"", ["grouping", "huge"]),
        ("MCP server: read and draft tools, `--allow-post` confirmation", "", ["threads", "ai-review"]),
        ("`--json`, `--jsonl`, `--fields`, `--limit/--offset`, exit codes, `commands --json`, `skill`, `guide`, `--wizard`, completions", "paging is visible on huge", ["huge", "any"]),
    ],
    "App chrome and setup (no special data)": [
        ("Settings, themes, fonts, zoom, keymap, command palette, hidden buttons, full screen", "", ["any"]),
        ("Tabs, drag to reorder, leave-review prompt, remembered filter/sort and position", "", ["any"]),
        ("`auth`, `host`, `doctor`, `cache list|prune`, `db stats|vacuum`, `config`", "`cache` is largest after opening huge", ["huge", "any"]),
    ],
}

PURPOSE = {
    "small-fix": "tiny diff, green CI", "threads": "review threads and a bot review", "old-side": "removed lines",
    "renames": "renames", "binary-images": "binaries and pictures", "large-files": "very large files",
    "huge": "10,000 files", "multi-commit": "many commits, a merge", "new-commits": "updated after opening",
    "force-push": "rewritten after opening", "ci-failing": "CI failed", "ci-pending": "CI pending",
    "ci-running": "CI running", "ci-canceled": "CI canceled", "ci-none": "no CI", "conflict": "merge conflict",
    "merged": "merged", "merged-ff": "merged (fast-forward)", "closed": "closed",
    "draft-overview": "draft, overview text, labels", "filters": "noisy and whitespace files",
    "edge-files": "odd files", "markdown": "Markdown diff", "grouping": "grouping rules",
    "languages": "syntax highlighting", "ai-review": "planted defects",
}


def render(requests, repo, numbers):
    def link(slug):
        if slug == "any":
            return "any"
        if slug not in numbers:
            return f"{slug} (not opened)"
        return f"[#{numbers[slug]}](https://github.com/{repo}/pull/{numbers[slug]}) {slug}"

    out = ["# Features and the requests that test them", "",
           "Generated by `scripts/corpus.py features`; edit `scripts/corpuslib/features.py`.", "",
           "`activity ...` means `scripts/corpus.py activity ...`; run `scripts/corpus.py reset` afterwards.", "",
           "## Requests", "", "| Request | Purpose | Title |", "| --- | --- | --- |"]
    for r in sorted(requests, key=lambda r: numbers.get(r.slug, 10**9)):
        out.append(f"| {link(r.slug)} | {PURPOSE[r.slug]} | {r.title} |")
    covered = set()
    for area, rows in AREAS.items():
        out += ["", f"## {area}", "", "| Feature or workflow | How | Requests |", "| --- | --- | --- |"]
        for feature, how, slugs in rows:
            covered.update(slugs)
            cells = [feature, how, ", ".join(link(s) for s in slugs)]
            out.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    unknown = covered - {r.slug for r in requests} - {"any"}
    unused = {r.slug for r in requests} - covered
    if unknown or unused:
        raise ValueError(f"features.py: unknown {sorted(unknown)}, unused {sorted(unused)}")
    out += ["", "## Not covered", "",
            "* Approve and request-changes from the tester: GitHub refuses both on your own request, and every "
            "request here is opened by the token's owner. Use a second account.",
            "* `mr request-review` for real: needs a second account.",
            "* GitLab: the merge requests come in a later ticket."]
    return "\n".join(out) + "\n"
