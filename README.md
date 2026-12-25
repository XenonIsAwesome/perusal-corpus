# perusal-corpus

A QA fixture for [Perusal](https://github.com/XenonIsAwesome/Perusal), the code-review app and `perusal-cli`.
It holds a small invented project ("Lanternfish", a parcel tracker), a scripted fake development history, and
real pull requests on that history, one or more for every Perusal feature (and, with
`--forge gitlab`, the same as merge requests). All names, authors and data are fake.

[FEATURES.md](FEATURES.md) maps each feature and QA workflow to the requests that exercise it. Start there.

## What is where

| | |
| --- | --- |
| `main` (this branch) | the tooling and these documents; no fake code is developed here |
| `corpus/trunk` | the fake project's main line (one commit ahead of where the requests branched) |
| `corpus/pr/<slug>` | the source branch of each request |
| `corpus/base/<slug>` | target branches of requests that need their own (merged, conflicting, huge, ...) |
| `fixtures/base/` | the files the trunk is built from |
| `scripts/corpus.py`, `scripts/corpuslib/` | history builder, request descriptions, GitHub and GitLab clients |
| `refs.lock` | the SHA every branch is built to |
| `pulls.json` | the request number of each scenario on this repository |
| `GITLAB.md`, `FEATURES-GITLAB.md` | the GitLab mirror |

The history under `corpus/` shares no commits with `main`, so changing the tooling never changes a fake SHA.

## Rebuild the history

Needs `git` and Python 3.9+; nothing else, and no network.

```sh
python3 scripts/corpus.py build    # writes .build/corpus.git and prints every ref
python3 scripts/corpus.py check    # SHAs match refs.lock, comments sit inside their diffs, 10,000 files
```

Authors, dates and contents are fixed (pictures and binaries are generated without zlib compression choices),
so every rebuild gives the same SHAs. After an intended change run `python3 scripts/corpus.py lock` and commit
`refs.lock`.

## Recreate the branches and requests

Needs the [GitHub CLI](https://cli.github.com) and a token in `GH_TOKEN` or `GITHUB_TOKEN` with the `repo` and
`workflow` scopes. Actions must be enabled on the repository. The repository is `origin`, or `--repo owner/name`.

```sh
python3 scripts/corpus.py recreate --dry-run    # reads only: what would be done
python3 scripts/corpus.py recreate
```

It pushes the branches, opens every request that is missing, posts the discussion, then does what each scenario
needs afterwards (more commits, a force-push, a merge, a close). It is safe to run again: existing requests are
kept, and a run that stopped half-way is finished. On a new, empty repository it recreates everything; numbers
will differ, so commit the new `pulls.json` and `FEATURES.md`.

Two things come from GitHub Actions inside the corpus, a few minutes after a request opens: the second
reviewer's "changes requested" review (on `threads`) and the commit statuses (including the one that stays
pending). The workflows are part of the fake history (`fixtures/base/.github/workflows/`). If Actions was off when
the requests were opened, turn it on and run:

```sh
for slug in small-fix threads ci-failing ci-pending ci-running ci-canceled; do
  python3 scripts/corpus.py activity rerun-ci $slug
done
python3 scripts/corpus.py recreate    # replies to the bot once its review is there
```


## Using it for QA

Sign in (`perusal-cli auth login github.com --from-cli`), pick a row in FEATURES.md and open the request:

```sh
perusal-cli review open github.com/XenonIsAwesome/perusal-corpus#1
```

For local-branch reviews, clone the repository and open a corpus branch against its target:

```sh
git clone https://github.com/XenonIsAwesome/perusal-corpus && cd perusal-corpus
git branch corpus/trunk origin/corpus/trunk && git branch corpus/pr/multi-commit origin/corpus/pr/multi-commit
perusal-cli review open .:corpus/pr/multi-commit --base corpus/trunk
```

Posting comments, reviews and thread actions on these requests is fine: that is what they are for. Some things
need something to happen on the host while a review is open:

```sh
python3 scripts/corpus.py activity push-more new-commits     # a new commit
python3 scripts/corpus.py activity force-push force-push     # replace the tip
python3 scripts/corpus.py activity rerun-ci ci-failing       # run the workflows again
python3 scripts/corpus.py activity reply threads             # a new reply
python3 scripts/corpus.py activity set-status ci-pending success
python3 scripts/corpus.py activity close closed              # or reopen
python3 scripts/corpus.py activity disposable                # a throwaway request, then:
python3 scripts/corpus.py activity merge tmp-...             # merge it
python3 scripts/corpus.py status                             # every request with its CI
python3 scripts/corpus.py reset                              # branches back to their canonical state
```

`reset` restores branches (on GitLab also closed or reopened requests and CI). It does not delete comments, reactions or reviews testers added.

## Keeping the corpus current

Every new or changed Perusal feature updates its QA **as part of the same work**: a workflow in Perusal's
[`qa/catalogue.md`](https://github.com/XenonIsAwesome/Perusal/blob/feat/perusal-cli/qa/catalogue.md), and here the
requests that exercise it plus their rows in `FEATURES.md`. (Requests are GitHub PRs; GitLab MRs once the mirror
exists.) Perusal's side of the rule is in its `docs/cli-workflow.md`, "QA and the corpus".

### A request for a new feature

If an existing request already shows the feature, only add the row (step 2), run `features` and `check`, and commit.

1. Add a `@scenario` function at the end of the scenarios in `scripts/corpuslib/scenarios.py` (before `build()`),
   so that the numbers of a rebuilt repository keep their order.
2. In `scripts/corpuslib/features.py`, add the slug to `PURPOSE` and name it in a row of `AREAS`.
3. Build and verify, without network:

   ```sh
   python3 scripts/corpus.py lock
   python3 scripts/corpus.py check
   ```

4. Open the request. This needs the token described under "Recreate the branches and requests", and it writes the
   new number to `pulls.json` and rewrites `FEATURES.md`:

   ```sh
   python3 scripts/corpus.py recreate --only <slug>
   ```

   Without a token, stop here and ask the repository owner to run it. Do not guess the number.
5. Commit `scripts/`, `refs.lock`, `pulls.json` and `FEATURES.md` and open a PR into `main`.
6. In Perusal, name the number in the workflow and run `scripts/refresh-corpus.sh <this checkout>`.

### A changed request

Edit its scenario, then run `lock` and `check`. `python3 scripts/corpus.py reset <slug>` pushes its new branches, and
`recreate --only <slug>` posts comments that are missing. Neither changes the title or description of a request that
is already open (edit those on the host), and `recreate` posts no comments on a request with later commits
(`new-commits`, `force-push`). A change to the trunk or `fixtures/base/` moves every branch: run `reset` with no slug.

### FEATURES.md

It is generated; edit `features.py`, never the file. After changing only `features.py`:

```sh
python3 scripts/corpus.py features
```

## GitLab

The same history and requests as merge requests: add `--forge gitlab` to any command and give it a token and a
project. [GITLAB.md](GITLAB.md) has the setup and what GitLab cannot represent; [FEATURES-GITLAB.md](FEATURES-GITLAB.md)
maps features to merge requests.

## Local GitLab in Docker

For testing Perusal against a self-hosted GitLab, without any account: one command starts GitLab CE in Docker on
`https://localhost:8929` with its own CA, and seeds it with this corpus.

```sh
python3 scripts/gitlab_stack.py up      # first start: about 12 minutes; later runs: seconds, and only fill gaps
python3 scripts/gitlab_stack.py down    # removes the container and all its data
```

Needs Docker with compose, `openssl`, `git`, Python 3.9+, about 5 GB of free memory and 1.5 GB to download.

| | |
| --- | --- |
| URL, project | `https://localhost:8929`, `root/perusal-corpus` |
| User, password | `root`, `Vq7-mLz2.Rt9-pXw4.Kd8` |
| Token (`api`) | `glpat-corpusqa0000000001` |
| Second reviewer | `corpus-bot`, token `glpat-corpusbot000000001` |
| CA file | `.build/gitlab-stack/ssl/ca.crt` |

These are public test values for a throwaway instance that listens on your machine only. Do not expose it.
`up` exits 3 if the instance is running but the requests no longer match the definitions (say, after QA activity);
`reset` restores them, and `down` then `up` gives a clean one.

### Automated tests and CI

`run` gives a command the environment it needs (`GITLAB_URL`, `GITLAB_TOKEN`, `GITLAB_PROJECT`,
`GITLAB_HOST_NAME`, `PERUSAL_CA_FILE`, `SSL_CERT_FILE`, `GIT_SSL_CAINFO`, git credentials for that URL):

```sh
python3 scripts/gitlab_stack.py up
python3 scripts/gitlab_stack.py run python3 scripts/corpus.py --forge gitlab verify
python3 scripts/gitlab_stack.py run ./your-tests.sh
python3 scripts/gitlab_stack.py down
```

Check out with full history (`fetch-depth: 0`). Optional settings: `GITLAB_STACK_PORT`, `GITLAB_STACK_HOST` (the
name tests reach it by), `GITLAB_STACK_BIND`, `GITLAB_STACK_VERSION`.

### Manual QA setup

1. `python3 scripts/gitlab_stack.py up`, then `eval "$(python3 scripts/gitlab_stack.py env)"` in the shell you
   test from. This sets `PERUSAL_CA_FILE`; start the desktop app from the same shell so that it sees it.
2. Sign in: `printf %s "$GITLAB_TOKEN" | perusal-cli auth login localhost:8929 --kind gitlab --token-stdin`
3. Open a request: `perusal-cli review open https://localhost:8929/root/perusal-corpus/-/merge_requests/1`
4. Follow [FEATURES-GITLAB.md](FEATURES-GITLAB.md), reading `localhost:8929/root/perusal-corpus` for
   `gitlab.com/GROUP/PROJECT`. `.build/FEATURES-GITLAB.md` has the same table with links.
5. `activity ...` and `reset` are `python3 scripts/corpus.py --forge gitlab ...` in that shell.
6. To sign in to the web page use the password above; the browser warns about the CA unless you import it.
7. Afterwards: `perusal-cli auth logout localhost:8929` and `python3 scripts/gitlab_stack.py down`.

## License

Files under `fixtures/base/engine/` are copied from Perusal; see `fixtures/base/LICENSE` (MIT).
