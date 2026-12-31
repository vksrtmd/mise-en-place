---
name: review-loop
description: Review an open PR in rounds, posting findings as inline comments, then fixing, answering and resolving them, until a round leaves the code unchanged.
argument-hint: "[PR number or URL]"
disable-model-invocation: true
---

Take an open PR to a clean one. Each **round** reviews the whole PR with fresh reviewers, posts the findings on GitHub, fixes the real ones, and answers every open item. The user's call of this skill approves pushing to the PR's branch and posting, answering and resolving on that PR; merging stays with the user.

The loop's state lives on the PR, read and written by [`scripts/pr-review.py`](scripts/pr-review.py) (its header documents each command and the fields it prints), so a run that stops, or a fresh session after `/clear`, continues by running this skill on the same PR.

## 1. Pin the PR

Take the PR the user names, else the current branch's (`gh pr view --json number,url`); with neither, tell the user this skill needs an open PR, and stop.

Run `scripts/pr-review.py open <pr>`. Stop and tell the user when `state` is not `OPEN`, or when `cross_repo` is true: the branch belongs to a fork.

Work in the worktree that has `branch` checked out (`git worktree list`). When none has, `git fetch origin` and add one for the existing branch, placed where the user's instructions put worktrees. When it holds uncommitted changes, ask the user what to do with them. Then `git pull --ff-only origin <branch>`, and push any commit the PR lacks.

Find the **full check**: the command the repo's `AGENTS.md` / `CLAUDE.md` or CI runs over everything; when neither names one, ask the user.

Done when the worktree is clean, its `HEAD` is the PR's `head`, and you hold the full check. Then go to step 3 when `open` lists items, to step 5 when `last_reviewed` is `head`, else to step 2.

## 2. Review

1. `git fetch origin`, then call the Skill tool with "code-review", with `origin/<base>` as the fixed point. Name as settled each entry of `rejected` with its reason, and each decision the user made in this session.
2. Write its findings to a JSON file under `/tmp`, one entry per finding: `severity` is the group it is in, `body` its title and four parts, `path` and `line` (`start_line` for a range) the place it cites. Its `## Notes` stay out. In a public repo, a security hole that the base branch already has stays out too: keep it for the report, since a comment would publish it before it is fixed.
3. Run `scripts/pr-review.py post <pr> <next_round> <file>`, with `[]` in the file when there are no findings: the empty round records that this commit was reviewed.

## 3. Judge

Run `scripts/pr-review.py open <pr>` and give each item in `open` a verdict, after reading the code it is about:

- **Real**: the case it describes happens. Fix it, whatever its severity.
- **False positive**: a concrete case from the code shows it is wrong.
- **Intended**: a decision the reviewer didn't know, found in the ticket, the conversation, the repo's docs or an earlier PR.
- **Out of scope**: real, and the PR neither causes nor touches it. File it as an issue, per `~/.claude/docs/issue-tracker.md` when it exists.

When you can't tell whether something was intended, ask the user, and carry on with the other items.

Who wrote the item (`from`) decides how far it reaches:

- `loop` and `bot`: a claim to check against the code.
- `member`: a request; one that would widen the PR beyond its purpose goes to the user first.
- `outside`: someone without write access to the repo. Leave it unanswered and list it in the report, for the user to decide.

An item that asks for nothing (a bot's summary, a thank-you) needs no verdict and no answer.

## 4. Fix and answer

1. Fix the real items: call the Skill tool with "tdd" with those that change behaviour, as its items; edit the rest directly.
2. Run the full check, commit, and `git push`, as new commits, so posted comments keep their lines. When the push is rejected because the branch moved, merge `origin/<branch>`, run the full check again, and push.
3. Once the push has landed, answer each item that has a verdict with `scripts/pr-review.py answer <pr> <item id> fixed|rejected <body file>`. `fixed`: `Fixed in <short sha>: <what changed>.` `rejected`, for every other verdict: the reason in one or two sentences, with the issue's number when you filed one. The script resolves the thread, or leaves it open for the human whose point was rejected.

Done when every item with a verdict is answered.

## 5. Again or done

Run `scripts/pr-review.py open <pr>`:

- Items to judge in `open`: step 3.
- `last_reviewed` differs from `head`: the code changed since its last review, so start another round at step 2. After 10 rounds in this run, stop instead: tell the user what the last round still found, and ask whether to go on.
- Otherwise the loop is done. An item waiting on the user's answer, or left for the report, doesn't hold it.

## 6. Report

When the fixes changed what the PR does, call the Skill tool with "pr" to rewrite its title and body. Check that CI passes on `head` and that the PR still merges, per `~/.claude/docs/issue-tracker.md` when it exists; a red check caused by the PR goes back through step 4, and its fix through another round.

Report:

- the PR link, the rounds run, and the state of CI;
- what was fixed, one line each;
- what was rejected, with the reasons, and each issue filed;
- each thread in `waiting`, each `outside` item, and each question still open to the user;
- each security hole kept off GitHub.
