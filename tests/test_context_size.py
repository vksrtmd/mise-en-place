#!/usr/bin/env python3
"""Runs the context-size hook on transcripts built in a temp dir; prints a line per wrong verdict and exits 1 when
any is wrong.

Usage: tests/test_context_size.py [hook]  (default hooks/context-size.sh; pass another copy to test it without
touching the worktree).
"""
import json
import os
import sys
import tempfile

import lib
from lib import ROOT, check, hook_run, jl, write

BOUNDARY = jl({"type": "system", "subtype": "compact_boundary"})
SUMMARY = jl({"type": "user", "isCompactSummary": True, "message": {"content": "summary"}})


def reply(tokens):
    """An assistant entry whose request carried `tokens` of context, most of it cached."""
    return jl({"type": "assistant", "message": {"id": "msg_%d" % tokens, "usage": {
        "input_tokens": 1000, "cache_read_input_tokens": tokens - 3000, "cache_creation_input_tokens": 2000,
        "output_tokens": 9}}})


def main():
    hook = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "hooks/context-size.sh")

    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, TMPDIR=tmp)

        def fire(lines, name, event="PostToolUse", **extra):
            """The context the hook adds, "" for none, when the transcript `name` holds `lines`."""
            path = os.path.join(tmp, name + ".jsonl")
            write(path, lines)
            code, out, err = hook_run(hook, "", env=env, raw=json.dumps(dict(
                {"hook_event_name": event, "transcript_path": path}, **extra)))
            check(code == 0 and not err, "context-size %s: exit %d, stderr %r" % (name, code, err))
            if not out:
                return ""
            got = json.loads(out)["hookSpecificOutput"]
            check(got["hookEventName"] == event, "context-size %s: answers %s to %s" % (name, got["hookEventName"], event))
            return got["additionalContext"]

        def want(label, got, needle):
            check(needle in got if needle else got == "", "context-size %s: got %r, want %r" % (label, got, needle))

        want("under 150k", fire([reply(149999)], "low"), "")
        want("empty transcript", fire([], "empty"), "")

        # One session growing: a notice per 50k step, whichever event sees it first.
        log = [reply(150000)]
        want("at 150k", fire(log, "grow", event="UserPromptSubmit"), "150k tokens")
        log.append(reply(199000))
        want("same step", fire(log, "grow"), "")
        log.append(reply(203000))
        want("next step", fire(log, "grow"), "203k tokens")
        log.append(jl({"type": "assistant", "message": {"id": "err", "usage": {"input_tokens": 0}}}))
        want("API error entry", fire(log, "grow"), "")
        log.append(reply(251000))
        want("past 250k", fire(log, "grow"), "now")
        # Until the first reply after a compaction, the last usage in the log is the old one.
        log += [BOUNDARY, SUMMARY]
        want("just compacted", fire(log, "grow", event="UserPromptSubmit"), "")
        log.append(reply(40000))
        want("after compaction", fire(log, "grow"), "")
        log.append(reply(160000))
        want("grown again", fire(log, "grow"), "160k tokens")

        want("subagent", fire([reply(300000)], "sub", agent_id="a1"), "")
        # Text that only quotes a boundary is none.
        want("quoted boundary", fire([reply(160000), jl({"type": "user", "message": {"content": BOUNDARY}})], "quote"),
             "160k tokens")
        # The hook reads only the log's end, so the first line it sees can be cut.
        big = jl({"type": "user", "message": {"content": "x" * 3000000}})
        want("long log", fire([big, reply(170000)], "long"), "170k tokens")
        code, out, err = hook_run(hook, "", env=env, raw=json.dumps({"transcript_path": tmp + "/none.jsonl"}))
        check((code, out, err) == (0, "", ""), "context-size missing transcript: %r" % ((code, out, err),))
    return lib.finish()


if __name__ == "__main__":
    sys.exit(main())
