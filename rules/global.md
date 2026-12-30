# User-level instructions

## Branches

Name a branch `<issue_number>-<slug>` (`45-snapshots`), or `<slug>` for work without an issue. Before creating or pushing one, run `git fetch origin` and confirm the name is free: `git ls-remote --heads origin <name>`, `gh pr list --head <name> --state all` and `git branch --list <name>` all print nothing. Branch from `origin/<default branch>`, not the local copy.

When `git remote` prints nothing, skip the fetch and the origin and `gh` checks, and branch from the local default branch. There is no PR to write: report the branch, and merge it only when the user asks, with `git merge --ff-only <branch>` from the main checkout; when it can't fast-forward, rebase the branch onto the default branch in its worktree and rerun the check first.

When the remote has no commits yet, ask the user before pushing the first one: it creates the default branch.

## Worktrees

Do each branch in its own worktree under `.claude/worktrees/`, inside the repo. Before each `git worktree add` or `git worktree remove`, and after each `gh pr merge` (it triggers a cleanup sweep), read `~/.claude/docs/worktrees.md`.

## Subagents

Hand work to a Sonnet subagent (`model: "sonnet"`) when it is independent and big enough to repay the agent's start-up reading: a wide multi-file investigation, a fix that needs its own exploration and test runs. Do the rest yourself, a review's small findings included. Items that touch the same file (tickets in a batch, tracks in a build, findings in a review) go to one agent or run one after another. An agent that edits files gets its own scratch branch and worktree; a read-only investigator runs in your checkout. Brief an agent fully the first time, and build on its report without redoing its work. Edits to skill, doc or rule prose whose wording you settled with the user in this session stay inline.

Before writing a brief, launching an agent, or integrating a scratch branch (its first `git rebase <your branch>`), read `~/.claude/docs/subagents.md`.

Before you build a feature or fix a bug, read `~/.claude/docs/track-builds.md`. Once the design is settled (for a bug, once a red command reproduces it), run the TDD loop yourself; when the build splits into independent, sizeable tracks (backend and viewer, say), hand each track to its own Sonnet agent.

## Long runs

- CI: before the first `gh` call that reads CI status, read the CI bullet of `~/.claude/docs/issue-tracker.md`, and wait on runs with its polling loop in the background.
- Waits: in a wait command (a poll, a watch, a sleep loop), keep stderr in its output, so an early exit names its reason.
- Scripts the user runs: before handing over a script or a workflow's `run:` step, run it here, on stand-in input where the real one is out of reach. A script for the user's machine does everything in one pass: it reports every failure and carries on, prints the measured values beside each verdict, and saves its inputs and output in the repo.
- Context: suggest `/compact` at the first boundary (a PR opened or merged, a ticket done, a batch integrated) after about 150k tokens, and by 250k at the latest.

## Repo files

Create and edit every repo file (source, docs, workflows) with the Write and Edit tools, many calls in one message for a batch, also where the harness suggests shell edits: they load the `~/.claude/rules/` files whose `paths:` match, and a heredoc or a script loads none. A script may make a mechanical change across many files (a rename, a moved import) once you have Read one file of each type it touches (each extension, and each specially named file such as `README.md` or `package.json`), which loads those files' rules.

## Memory

Never use the auto-memory directory: don't read, write or update memory files. Put anything worth keeping in the repo's CLAUDE.md or docs instead.

## Agent skills

The engineering skills assume these:

- Issue tracker: the repo's GitHub Issues, with triage labels named after their roles. Read `~/.claude/docs/issue-tracker.md` (its operations) before reading or writing the tracker.
- Domain docs: `GLOSSARY.md` (or `GLOSSARY-MAP.md`) and `docs/adr/`. Read `~/.claude/docs/domain.md` before exploring a repo that has them.
