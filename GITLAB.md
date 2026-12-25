# The GitLab mirror

The same fake history and the same 26 requests, as merge requests on a GitLab project. The history, the
descriptions and the discussion are the ones the GitHub side uses (`scripts/corpuslib/scenarios.py`); only the
host calls differ (`scripts/corpuslib/gitlab.py`, standard library only). [FEATURES-GITLAB.md](FEATURES-GITLAB.md)
maps Perusal features to the merge requests.

## Set up

Needs `git`, Python 3.9+ and a clone with full history (not `--depth`). The GitHub CLI is not needed.

| Variable | Meaning |
| --- | --- |
| `GITLAB_TOKEN` | access token with the `api` scope; its owner opens every request. Needs at least Maintainer on the project (project settings and protected `main`); Owner to restore `ci-pending` |
| `GITLAB_PROJECT` | `group/name` (or pass `--repo group/name` before the command) |
| `GITLAB_URL` | the instance, default `https://gitlab.com`; `https` unless it is on this machine |
| `GITLAB_BOT_TOKEN` | optional, `api` scope: a second account that posts the second reviewer's comment and thread. Without it they come from your own account, prefixed `bot:`. On a private project that account must be a member |

The tokens are read from the environment. They are not written to any file or put on a command line.

```sh
export GITLAB_PROJECT=group/perusal-corpus
export GITLAB_TOKEN=...            # from your password manager or CI secrets
python3 scripts/corpus.py --forge gitlab recreate --dry-run    # reads only: what would be done
python3 scripts/corpus.py --forge gitlab recreate              # ends with `verify`
```

A dry run without credentials also works; it assumes an empty project.

`recreate` creates the project (private) if it does not exist, pushes `origin/main` as its `main`, turns Auto
DevOps off, pushes the fake branches and opens whatever is missing. It is safe to run again. Numbers are written to
`pulls.gitlab.json` (not committed: it belongs to your project), and a copy of the features table with links to
`.build/FEATURES-GITLAB.md`. On a new project the numbers are 1 to 26, in the order of that table.

After a tooling change on GitHub, update the mirror's `main` (the URL is your project):

```sh
git fetch origin && git push https://gitlab.com/group/perusal-corpus.git origin/main:main
```

## Day to day

Every command takes `--forge gitlab`: `status`, `verify`, `reset [SLUG...]`, `activity ...`, `features`.

```sh
python3 scripts/corpus.py --forge gitlab activity push-more new-commits
python3 scripts/corpus.py --forge gitlab activity set-status ci-running success
python3 scripts/corpus.py --forge gitlab reset
python3 scripts/corpus.py --forge gitlab verify
```

`verify` compares each merge request with its definition: state, head, draft, labels, assignee, conflict,
pipeline state, comments, threads, replies, resolved state, reactions and the second reviewer. It does not count
duplicates. It exits 3 when something differs, for example after `activity`; `reset` undoes branches, closed or
reopened requests and pipelines, but not added comments.

Sign in to Perusal with `perusal-cli auth login gitlab.com --from-cli` (the `glab` login), then
`perusal-cli review open https://gitlab.com/group/perusal-corpus/-/merge_requests/1`.

## CI

CI is **commit statuses**, not a `.gitlab-ci.yml`: GitLab gathers the statuses of a commit into one external
pipeline on the merge request. No runner or CI minutes are needed, the states are exact and stay put, and the fake
history keeps the same SHAs as on GitHub (adding a file to it would change them).

| Request | Statuses | Pipeline shows |
| --- | --- | --- |
| `small-fix` | `unit-tests`, `corpus/license-check` succeeded | passed |
| `ci-failing` | `unit-tests` failed | failed |
| `ci-pending` | `corpus/deploy-preview` pending | pending |
| `ci-running` | `unit-tests` succeeded, `slow-integration` running | running |
| `ci-canceled` | `unit-tests` succeeded, `cancels-itself` canceled | canceled |
| `ci-none`, `conflict` | none | no pipeline |
| all others | `unit-tests` succeeded | passed |

Nothing finishes by itself: `ci-running` runs until you `activity set-status ci-running success`.

A pipeline that has had a finished status shows "running", never "pending" again. To restore `ci-pending`, `reset`
deletes its pipeline and posts the status afresh, which needs the Owner role.

## What GitLab cannot represent, or does differently

| GitHub | Here |
| --- | --- |
| Review with a verdict (the bot requests changes) | no review object: a comment and a thread |
| Request changes on submit | Perusal refuses it for GitLab |
| Approve or request-changes refused on your own request | approval rules are a project setting |
| Viewed files synced to the host | no such API; marks stay local |
| Actions check runs, a skipped job | statuses in one pipeline; no job log and no skipped job |
| Bot account type | a normal account; the thread starts with `bot:` |
| Draft flag | the title starts with `Draft: ` |
| `+1`, `-1`, `hooray` reactions | award emoji `thumbsup`, `thumbsdown`, `tada` |
| `suggestion` block on a multi-line comment | written as `suggestion:-N+0` |
| Outdated threads | GitLab keeps a thread on the diff it was made on; its API has no `outdated` flag |
| `refs/pull/N/head` | `refs/merge-requests/N/head` |
| Resolving a thread needs GraphQL | REST |
| 10,000 files listed on the request | gitlab.com counts `huge` as `3000+`; Perusal shows all 10,000 |

As on GitHub, everything is authored by the token's owner at the time of the run (the fake authors and dates are
in the commits only), so approving as the tester and `mr request-review` for real need a second account.

A public project lets anyone signed in to GitLab comment on the requests.
