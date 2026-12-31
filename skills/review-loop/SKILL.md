---
name: review-loop
description: Review an open PR in rounds, posting findings as inline comments, then fixing, answering and resolving them, until a round leaves the code unchanged.
argument-hint: "[PR number or URL]"
disable-model-invocation: true
---

Take an open PR to a clean one. Each **round** reviews the whole PR with fresh reviewers, posts the findings on GitHub, fixes the real ones, and answers every item it judged. The user's call of this skill approves pushing to the PR's branch and posting, answering and resolving on that PR; merging stays with the user.

The loop's state lives on the PR, read and written by [`scripts/pr-review.py`](scripts/pr-review.py) (its header documents each command and the fields it prints), so a run that stops, or a fresh session after `/clear`, continues by running this skill on the same PR.

An item in the script's `open` list is **left** when it is `from` `outside`, asks for nothing (a bot's summary, a thank-you), or waits on the user's answer. Every other item there is **to judge**.

## 1. Pin the PR

Take the PR the user names, else the current branch's (`gh pr view --json number,url`); with neither, tell the user this skill needs an open PR, and stop.

Run `scripts/pr-review.py open <pr>`. Stop and tell the user when `state` is not `OPEN`, or when `cross_repo` is true: the branch belongs to a fork.

Work in the worktree that has `branch` checked out (`git worktree list`). When none has, `git fetch origin` and add one for the existing branch, placed where the user's instructions put worktrees. When it holds uncommitted changes, ask the user what to do with them. Then `git pull --ff-only origin <branch>`, or, when it can't fast-forward, merge `origin/<branch>`; push any commit the PR lacks.

Find the **full check**: the command the repo's `AGENTS.md` / `CLAUDE.md` or CI runs over everything; when neither names one, ask the user. Run it once now. A failure that also happens on `origin/<base>`, checked in a scratch worktree, is **standing**; the PR caused any other.

Done when the worktree is clean, its `HEAD` is the PR's `head`, and you hold the full check and its standing failures. Then go to step 5, which picks the next step.

## 2. Review

1. `git fetch origin`, then call the Skill tool with "code-review", with `origin/<base>` as the fixed point. Name as settled each entry of `rejected` with its reason, each decision the user made in this session, and each item in `open` or `waiting` whose `from` is not `outside`, as already posted on the PR.
2. Write its findings to a JSON file under `/tmp`, one entry per finding: `severity` is the group it is in, `body` its title and four parts, `path` and `line` (`start_line` for a range) the place it cites. Its `## Notes` stay out. In a public repo, a security hole that the base branch already has stays out too, since a comment would publish it before it is fixed: tell the user about it as soon as the review returns, because the PR holds no record of it.
3. Run `scripts/pr-review.py post <pr> <next_round> <file>`, with `[]` in the file when there are no findings: the empty round records that this commit was reviewed. When it reports that the PR's head moved, `git pull --ff-only origin <branch>` and redo this step from the start: the findings are about older code.

Done when `post` prints the round as posted.

## 3. Judge

Run `scripts/pr-review.py open <pr>` and give each item to judge a verdict, after reading the code it is about:

- **Real**: the case it describes happens. Fix it, whatever its severity. An item that a commit made after its `created` time already fixed is Real too: answer it `fixed` with that commit.
- **False positive**: a concrete case from the code shows it is wrong.
- **Intended**: a decision the reviewer didn't know, found in the ticket, the conversation, the repo's docs or an earlier PR.
- **Out of scope**: real, and the PR neither causes nor touches it. File it as an issue, per `~/.claude/docs/issue-tracker.md` when it exists, unless an issue already covers it. In a public repo, a security hole goes to the user instead, as in step 2.

An item whose last reply is this loop's own answer was cut off before its thread resolved: give it the same verdict again.

Who wrote an item (`from`) decides how far it reaches: `loop` and `bot` items are claims to check against the code; a `member` item is a request, and one that would widen the PR beyond its purpose goes to the user first.

When you can't tell whether something was intended, ask the user and carry on with the other items; once they answer, judge that item.

Done when every item in `open` has a verdict or is left.

## 4. Fix and answer

With no code to change, skip to substep 3 below and answer.

1. Fix the real items: call the Skill tool with "tdd" with those that change behaviour, as its items; edit the rest directly.
2. Run the full check until it shows no failure beyond the standing ones, commit, and `git push`, as new commits, so posted comments keep their lines. When the push is rejected because the branch moved, `git fetch origin`, merge `origin/<branch>`, run the full check again, and push.
3. Once the push has landed, answer each item that has a verdict with `scripts/pr-review.py answer <pr> <item id> fixed|rejected <body file>`. `fixed`: `Fixed in <short sha>: <what changed>.` `rejected`, for every other verdict: the reason in one or two sentences, with the issue's number when there is one. The script resolves the thread, or leaves it open for the human whose point was rejected.

Done when every item with a verdict is answered.

## 5. Again or done

Run `scripts/pr-review.py open <pr>` and take the first that holds:

- `open` has an item to judge: step 3.
- `last_reviewed` differs from `head` or from the worktree's `HEAD` (GitHub can lag a few seconds behind a push): the code has no review yet or changed since its last one, so start a round at step 2. After 10 rounds in this run, stop instead: tell the user what the last round still found, and ask whether to go on.
- Otherwise the loop is done: step 6.

## 6. Report

When the fixes changed what the PR does, call the Skill tool with "pr" to rewrite its title and body. Check that CI passes on `head` and that the PR still merges, per `~/.claude/docs/issue-tracker.md` when it exists; a red CI check or full-check failure the PR causes goes back through step 4, and a PR that no longer merges gets `origin/<base>` merged into its branch, the full check run, and a push. Whenever this step pushes a commit, return to step 5, so the new code gets its round.

Report:

- the PR link, the rounds run, the state of CI, and the full check's standing failures;
- what was fixed, one line each;
- what was rejected, with the reasons, and each issue filed;
- each thread in `waiting`, each item left in `open`, and each question still open to the user;
- each security hole kept off GitHub.
