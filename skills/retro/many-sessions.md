# A retro of 3 or more sessions

One **reader**, a subagent, runs step 1 of [`SKILL.md`](SKILL.md) on each session, so no single context has to hold them all. The orchestrator follows the first section, a reader the second.

## Orchestrator

Read no session yourself: launch one Sonnet subagent (`model: "sonnet"`) per session, all in one batch, handing it the path of this file and of `SKILL.md` (both under the base directory the skill loaded from), the session id, its project dir and the role `reader`.

Step 1 is done when every reader's report is in. Then tell the user which sessions were read, the agents each report names and the top themes so far, and go on to step 2 in the same turn. Step 2 sorts the reports into categories and counts rule breaks across sessions, opening a transcript only where a report leaves a cause open or the rule count needs it.

## Reader

Run step 1's substeps on your one session until its done criterion holds, then step 2's signals and its confirm paragraph, leaving the categories and the `⏸` overlap check to the orchestrator. You are done when every signal has instances or reads `clean`.

Your report is your final message after your last tool call (the handback carries only that message). In this order:

1. `<project>/<session id>`, the full id.
2. Per signal, each instance, cited `<agent id8 or main> @line[ ×N]`, with the digest lines it rests on verbatim (hedges beside the `brief:` limits above them). Under Broken rules, every break, a harmless one included, with what it cost. Under Left state, each branch, worktree and PR the session created, marking those merged or closed after its last entry.
3. Each window's cause no signal took, when it cost something (a stop, a redo, a wrong result, state left behind, wasted calls or time), cited, with one count for the harmless rest.
4. Each brief an agent corrected or worked around, cited.
5. Each agent you read, with id8, model, goal in a clause and which agents ran at the same time.
6. Verbatim: every block's stats line under its `## ` heading, the `## agents by out tokens` section and the repeated-across-agents sections.
