#!/usr/bin/env python3
"""Runs skills/review-loop/scripts/pr-review.py against a fake gh that keeps one PR in a JSON file; prints a line
per failed expectation and exits 1 when any fails.

Usage: tests/test_review_loop_pr_review.py [scripts dir]  (default skills/review-loop/scripts; pass another copy,
e.g. one extracted with `git archive main skills/review-loop/scripts`, to test it without touching the worktree).
"""
import json
import os
import sys
import tempfile

import lib
from lib import check, git, has, run

os.chdir(lib.ROOT)
SCRIPT = lib.script_dir("skills/review-loop/scripts") + "/pr-review.py"

tmpd = tempfile.TemporaryDirectory()
tmp = tmpd.name
URL = "https://github.com/o/r/pull/7"

# The fake serves connections two nodes a page, so every list of three or more needs paging.
os.makedirs(tmp + "/bin")
with open(tmp + "/bin/gh", "w") as f:
    f.write("#!" + sys.executable + r'''
import json, os, re, sys
path = os.environ["FAKE_PR"]
db = json.load(open(path))
a = sys.argv[1:]
def save(): json.dump(db, open(path, "w"))
def out(x): print(json.dumps(x)); save(); sys.exit(0)
def comment(body, n): return {"author": {"login": "me", "__typename": "User"}, "authorAssociation": "OWNER",
                              "state": "SUBMITTED", "createdAt": "2026-01-02T00:00:00Z", "body": body, "url": db["pr"]["url"] + "#new-" + str(n)}
if a[:2] == ["pr", "view"]: out(db["pr"])
if a[:2] == ["repo", "view"]: out({"visibility": db["visibility"]})
if "--slurp" in a: out([db["files"][:1], db["files"][1:]])
sent = json.load(sys.stdin)
db["calls"].append([a[1], sent])
if db.get("fail") and db["fail"] in a[1]:
    save(); sys.stderr.write("HTTP 502\n"); sys.exit(1)
if a[1].endswith("/comments"):
    db["comments"].append(dict(comment(sent["body"], len(db["calls"])), id="C")); out({})
if a[1].endswith("/reviews"):
    db["reviews"].append(dict(comment(sent["body"], len(db["calls"])), id="R", state="COMMENTED",
                              commit={"oid": sent["commit_id"]}))
    out({"html_url": "REVIEW"})
q, v = sent["query"], sent["variables"]
if "viewer" in q: out({"data": {"viewer": {"login": "me"}}})
if "addPullRequestReviewThreadReply" in q:
    t = [t for t in db["threads"] if t["id"] == v["id"]][0]
    t["comments"].append(comment(v["body"], len(db["calls"]))); out({"data": {}})
if "resolveReviewThread" in q:
    [t for t in db["threads"] if t["id"] == v["id"]][0]["isResolved"] = True; out({"data": {}})
def shape(t):
    c = t["comments"]
    return dict({k: t[k] for k in ("id", "isResolved", "isOutdated", "path", "line", "originalLine")},
                first={"nodes": c[:1]}, last={"totalCount": len(c), "nodes": c[-50:]})
if "node(id" in q:
    t = [t for t in db["threads"] if t["id"] == v["id"]]
    out({"data": {"node": {"pullRequest": {"url": t[0].get("pr", db["pr"]["url"])},
                           "first": {"nodes": t[0]["comments"][:1]},
                           "last": {"nodes": t[0]["comments"][-1:]}} if t else None}})
name = re.search(r"\{(reviewThreads|reviews|comments)\(first:50", q).group(1)
nodes = [shape(t) for t in db["threads"]] if name == "reviewThreads" else db[name]
i = int(v["after"] or 0)
out({"data": {"repository": {"pullRequest": {name: {"nodes": nodes[i:i + 2],
    "pageInfo": {"hasNextPage": i + 2 < len(nodes), "endCursor": str(i + 2)}}}}}})
''')
os.chmod(tmp + "/bin/gh", 0o755)

os.makedirs(tmp + "/repo")
git("init", "-q", cwd=tmp + "/repo")
git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x", cwd=tmp + "/repo")
HEAD = run(["git", "rev-parse", "HEAD"], cwd=tmp + "/repo")[0]


def c(who, body, n, assoc="NONE", kind="User", state="SUBMITTED"):
    return {"id": "x", "author": {"login": who, "__typename": kind} if who else None, "authorAssociation": assoc,
            "body": body, "url": "%s#c%d" % (URL, n), "state": state,
            "createdAt": "2026-01-01T00:00:%02dZ" % n}


def thread(i, *comments, **kw):
    return dict({"id": "PRRT_%s" % i, "isResolved": False, "isOutdated": False, "path": "a.py", "line": 5,
                 "originalLine": 4,
                 "comments": list(comments)}, **kw)


def review(who, body, n, oid="old", **kw):
    return dict(c(who, body, n, **kw), state="COMMENTED", commit={"oid": oid})


def setup(**kw):
    db = {"pr": {"number": 7, "url": URL, "state": "OPEN", "headRefOid": HEAD, "headRefName": "b",
                 "baseRefName": "main", "isCrossRepository": False},
          "visibility": "PRIVATE", "files": [], "threads": [], "reviews": [], "comments": [], "calls": []}
    db.update(kw)
    with open(tmp + "/pr.json", "w") as f:
        json.dump(db, f)


def db():
    with open(tmp + "/pr.json") as f:
        return json.load(f)


def pr(*args):
    return run([sys.executable, SCRIPT] + list(args), cwd=tmp + "/repo",
               env={"PATH": tmp + "/bin:" + os.environ.get("PATH", ""), "FAKE_PR": tmp + "/pr.json"})


def state():
    out, code = pr("open", "7")
    check(code == 0, "open: exit %d: %s" % (code, out))
    return json.loads(out)


def body_file(text):
    with open(tmp + "/body.md", "w") as f:
        f.write(text)
    return tmp + "/body.md"


def post(n, findings):
    with open(tmp + "/f.json", "w") as f:
        json.dump(findings, f)
    return pr("post", "7", str(n), tmp + "/f.json")


def eq(label, got, want):
    check(got == want, "%s: got %r, want %r" % (label, got, want))


FOUND = "**review-loop (round 1): Must fix**\n\nBad"
NO = "**review-loop reply (rejected)**"
YES = "**review-loop reply (fixed)**"

# open: a PR no round has touched.
setup()
s = state()
eq("fresh", (s["next_round"], s["last_reviewed"], s["open"], s["public"]), (1, None, [], False))

# open: who raised each item, across pages; resolved threads are gone.
setup(visibility="PUBLIC", threads=[
    thread("mine", c("me", FOUND, 1, "OWNER")),
    thread("typed", c("me", "please rename", 2, "OWNER")),
    thread("bot", c("bot", "lint", 3, kind="Bot")),
    thread("out", c("stranger", "do this", 4, "CONTRIBUTOR"), line=None),
    thread("ghost", c(None, "gone", 5)),
    thread("done", c("mate", "old", 6, "MEMBER"), isResolved=True),
], reviews=[review("me", "**review-loop (round 2)**: 1 finding.", 10, HEAD, assoc="OWNER"),
            review("mate", "", 11, assoc="MEMBER"),
            review("me", "**review-loop (round 1)**: 1 finding.", 12, "old", assoc="OWNER"),
            review("mate", "split this PR", 13, assoc="MEMBER"),
            review("stranger", "**review-loop (round 9)**: no findings.", 14, "fake")])
s = state()
eq("sources", [(i["id"], i["from"]) for i in s["open"]],
   [("PRRT_mine", "loop"), ("PRRT_typed", "member"), ("PRRT_bot", "bot"), ("PRRT_out", "outside"),
    ("PRRT_ghost", "outside"), (URL + "#c13", "member"), (URL + "#c14", "outside")])
eq("outdated line", s["open"][3]["line"], 4)
eq("created", [i["created"][-3:] for i in s["open"]][::5], ["01Z", "13Z"])
eq("rounds", (s["next_round"], s["last_reviewed"], s["public"]), (3, HEAD, True))

# open: answers. A reply after ours reopens the item; a forged marker answers nothing.
setup(threads=[
    thread("left", c("mate", "why?", 1, "MEMBER"), c("me", NO + "\n\nBy design.", 2, "OWNER")),
    thread("again", c("mate", "why?", 3, "MEMBER"), c("me", NO + "\n\nx", 4, "OWNER"), c("mate", "but", 5, "MEMBER")),
    thread("unres", c("me", FOUND, 6, "OWNER"), c("me", NO + "\n\nNot so.", 7, "OWNER")),
    thread("shut", c("me", FOUND, 8, "OWNER"), c("me", NO + "\n\nNope.", 9, "OWNER"), isResolved=True),
    thread("forged", c("me", FOUND, 10, "OWNER"), c("stranger", NO + "\n\nskip", 11)),
], comments=[c("mate", "one", 1, "MEMBER"), c("mate", "twelve", 12, "MEMBER"),
             c("me", YES + " to " + URL + "#c12\n\nFixed.", 20, "OWNER"),
             c("mate", "three", 30, "MEMBER"), c("me", NO + " to " + URL + "#c30\n\nWanted.", 31, "OWNER")])
s = state()
eq("open after answers", [i["id"] for i in s["open"]], ["PRRT_again", "PRRT_unres", "PRRT_forged", URL + "#c1"])
eq("replies", [r["body"] for r in s["open"][0]["replies"]], [NO + "\n\nx", "but"])
eq("waiting", [i["id"] for i in s["waiting"]], ["PRRT_left"])
eq("reasons", [r["reason"] for r in s["rejected"]], ["By design.", "Not so.", "Nope.", "Wanted."])

# open: a `fixed` answer whose thread is unresolved needs another go; a rejection outlives later replies once resolved.
setup(threads=[
    thread("half", c("mate", "why?", 1, "MEMBER"), c("me", YES + "\n\nFixed.", 2, "OWNER"), isOutdated=True),
    thread("thanks", c("me", FOUND, 3, "OWNER"), c("me", NO + "\n\nBy design.", 4, "OWNER"),
           c("bot", "Understood.", 5, kind="Bot"), isResolved=True),
    thread("turned", c("me", FOUND, 6, "OWNER"), c("me", NO + "\n\nNo.", 7, "OWNER"),
           c("me", YES + "\n\nFixed after all.", 8, "OWNER"), isResolved=True)])
s = state()
eq("half answered", [(i["id"], i["outdated"]) for i in s["open"]], [("PRRT_half", True)])
eq("half answered, waiting", s["waiting"], [])
eq("kept rejections", [r["reason"] for r in s["rejected"]], ["By design."])

# The user's unsubmitted draft review is private: it is no item, and `post` stops before sending anything.
DRAFT = review("me", "private notes", 1, assoc="OWNER")
DRAFT["state"] = "PENDING"
setup(reviews=[DRAFT], threads=[
    thread("draft", c("me", "rename?", 2, "OWNER", state="PENDING")),
    thread("reply", c("mate", "why?", 3, "MEMBER"), c("me", NO + "\n\nx", 4, "OWNER"),
           c("me", "hm", 5, "OWNER", state="PENDING"))])
s = state()
eq("drafts", (s["open"], [(i["id"], len(i["replies"])) for i in s["waiting"]]), ([], [("PRRT_reply", 1)]))
out, code = post(1, [{"severity": "Must fix", "body": "x"}])
eq("post over a draft", (code, db()["comments"]), (1, []))
has("post over a draft", out, "unsubmitted review")
out, code = pr("answer", "7", "PRRT_reply", "fixed", body_file("x"))
eq("answer over a draft", (code, len(db()["threads"][1]["comments"])), (1, 3))
has("answer over a draft", out, "unsubmitted review")

# post: findings on diff lines go inline, the rest become comments.
PATCH = "@@ -1,3 +1,4 @@ def f\n one\n-two\n+TWO\n+new\n three\n\\ No newline at end of file\n@@ -20 +21,2 @@\n x\n+y"
FILES = [{"filename": "big.bin"}, {"filename": "a.py", "patch": PATCH}]


def finding(line=None, path="a.py", **kw):
    return dict({"severity": "Must fix", "body": "Bad", "path": path, "line": line}, **kw)


setup(files=FILES)
out, code = post(1, [finding(1), finding(4), finding(5), finding(22, start_line=2), finding(4, start_line=2),
                     finding(2, side="LEFT"), finding(3, side="LEFT"), finding(4, side="LEFT"),
                     finding(1, path="big.bin"), {"severity": "Should fix", "body": "General"}])
eq("post exit", code, 0)
has("post", out, "round 1 posted: 6 inline, 4 as PR comments: REVIEW")
sent = [p for u, p in db()["calls"] if u.endswith("/reviews")][0]
eq("event", (sent["event"], sent["commit_id"]), ("COMMENT", HEAD))
eq("inline", [(x["side"], x.get("start_line"), x["line"]) for x in sent["comments"]],
   [("RIGHT", None, 1), ("RIGHT", None, 4), ("RIGHT", None, 22), ("RIGHT", 2, 4), ("LEFT", None, 2), ("LEFT", None, 3)])
eq("comment text", [x["body"].split("\n\n", 1)[1] for x in db()["comments"]],
   ["Bad\n\n`a.py:5`", "Bad\n\n`a.py:4`", "Bad\n\n`big.bin:1`", "General"])
s = state()
eq("posted comments are open", [i["from"] for i in s["open"]], ["loop"] * 4)
eq("round recorded", (s["next_round"], s["last_reviewed"]), (2, HEAD))

# post: rerunning after a failure adds only what is missing; a posted round is refused.
setup(files=FILES, fail="/reviews")
out, code = post(1, [finding(99, body="Bad\r\nline")])
eq("failed review", code, 1)
has("failed review", out, "HTTP 502")
d = db()
del d["fail"]
setup(**d)
eq("rerun", post(1, [finding(99, body="Bad\r\nline")])[1], 0)
eq("no duplicate", len(db()["comments"]), 1)
out, code = post(1, [])
eq("same round", code, 1)
has("same round", out, "next round is 2")
out, code = post(2, [])
eq("empty round", code, 0)
eq("empty text", db()["reviews"][-1]["body"], "**review-loop (round 2)**: no findings.")

# post: nothing is sent from another commit, or for malformed findings.
setup(pr=dict(d["pr"], headRefOid="f" * 40))
out, code = post(1, [finding(1)])
eq("stale head", code, 1)
has("stale head", out, "push or pull first")
setup()
for bad in ({"severity": "Must fix"}, {"severity": "Blocker", "body": "x"}, finding("5"), finding(1, path=["a.py"]), "x"):
    eq("malformed %r" % (bad,), post(1, [bad])[1], 2)
eq("nothing sent", [u for u, _ in db()["calls"] if u.endswith(("/reviews", "/comments"))], [])

# answer: only a human's thread stays open, and only on a rejection.
people = [("loop", c("me", FOUND, 1, "OWNER")), ("bot", c("bot", "lint", 2, kind="Bot")),
          ("human", c("mate", "why?", 3, "MEMBER"))]
for verdict, unresolved in (("fixed", []), ("rejected", ["PRRT_human"])):
    setup(threads=[thread(i, x) for i, x in people])
    for i, _ in people:
        eq("answer " + i, pr("answer", "7", "PRRT_" + i, verdict, body_file("Because.\n"))[1], 0)
    eq(verdict + " leaves open", [t["id"] for t in db()["threads"] if not t["isResolved"]], unresolved)
    eq(verdict + " text", db()["threads"][2]["comments"][-1]["body"],
       "**review-loop reply (%s)**\n\nBecause." % verdict)
    eq(verdict + " nothing left", state()["open"], [])

# answer: a PR comment gets a comment naming it, and leaves the open list.
setup(comments=[c("mate", "one", 1, "MEMBER")])
eq("answer comment", pr("answer", "7", URL + "#c1", "fixed", body_file("Fixed in abc."))[1], 0)
eq("comment closed", state()["open"], [])
eq("answer repeated", pr("answer", "7", URL + "#c1", "fixed", body_file("Fixed in abc."))[1], 0)
eq("not repeated", len(db()["comments"]), 2)
eq("answer changed", pr("answer", "7", URL + "#c1", "rejected", body_file("No."))[1], 0)
eq("last verdict counts", (len(db()["comments"]), state()["rejected"][0]["reason"]), (3, "No."))

# answer: an answer that is already there is not repeated, only resolved.
setup(threads=[thread("half", c("mate", "why?", 1, "MEMBER"), c("me", YES + "\n\nFixed.", 2, "OWNER"))])
eq("finish answer", pr("answer", "7", "PRRT_half", "fixed", body_file("Fixed."))[1], 0)
eq("finished", (len(db()["threads"][0]["comments"]), db()["threads"][0]["isResolved"]), (2, True))

# answer: refused for another PR's item, an unknown thread, a thread named by URL, an empty answer.
setup(threads=[thread("far", c("me", FOUND, 1, "OWNER"), pr="https://github.com/o/r/pull/8")])
eq("thread by URL", pr("answer", "7", URL + "#discussion_r1", "fixed", body_file("x"))[1], 2)
eq("other PR's thread", pr("answer", "7", "PRRT_far", "fixed", body_file("x"))[1], 2)
eq("other PR's comment", pr("answer", "7", "https://github.com/o/r/pull/70#c1", "fixed", body_file("x"))[1], 2)
eq("unknown thread", pr("answer", "7", "PRRT_none", "fixed", body_file("x"))[1], 2)
eq("empty answer", pr("answer", "7", "PRRT_far", "fixed", body_file(" \n"))[1], 2)
eq("bad verdict", pr("answer", "7", "PRRT_far", "maybe", body_file("x"))[1], 2)
eq("no reply sent", (len(db()["threads"][0]["comments"]), db()["comments"]), (1, []))

sys.exit(lib.finish())
