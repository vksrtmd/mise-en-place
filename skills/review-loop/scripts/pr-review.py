#!/usr/bin/env python3
"""Reads and writes a review loop's state on a GitHub PR, through `gh`. Run it inside the PR's checkout.

  pr-review.py open <pr>                                 print the PR's state as JSON (posts nothing)
  pr-review.py post <pr> <round> <findings.json>         post one round's findings
  pr-review.py answer <pr> <item id> fixed|rejected <body file>   answer one open item

<pr> is a number or URL. Exit codes: 0 done, 1 a `gh` call failed or the state forbids the action, 2 usage.

`open` prints: number, url, state, public, cross_repo, base, branch, head, last_reviewed (the commit the last
round reviewed, null before the first), next_round, and three lists:
  open      items to answer: id, from (loop, member, bot, outside), author, path, line, outdated (the line
            is from an older commit), url, created, body, and the thread's later messages as replies
  waiting   a human's threads answered with a rejection and left for them
  rejected  earlier findings answered `rejected`, each with its reason

findings.json is a list of {"severity", "body", "path", "line", "start_line"?, "side"?}; [] posts a round without
findings. A finding on a line the PR's diff shows becomes an inline comment, any other a PR comment. `post` needs the
local HEAD to be the PR's head, and is safe to rerun after a failure.

`answer` replies to a thread and resolves it, except a human's thread answered `rejected`, which stays open for
them. A PR comment or review body can't be resolved, so its answer is a PR comment naming its URL. An answer that is
already there with the same verdict isn't posted again. Like `post`, answering a thread stops while the signed-in user
has an unsubmitted review on the PR.

Every body posted here starts with `**review-loop`. The marker counts only on the signed-in user's own comments, so
nobody else can fake a round or an answer.
"""
import json
import re
import subprocess
import sys

SEVERITIES = ("Must fix", "Should fix", "Nice to have")
FINDING = re.compile(r"\*\*review-loop \(round (\d+)\): ")
ROUND = re.compile(r"\*\*review-loop \(round (\d+)\)\*\*")
REPLY = re.compile(r"\*\*review-loop reply \((fixed|rejected)\)\*\*(?: to (\S+))?\s*")

COMMENT = "author{login __typename} authorAssociation body url createdAt"
CONNECTIONS = {
    "reviewThreads": "id isResolved isOutdated path line originalLine first:comments(first:1){nodes{state %s}} "
                     "last:comments(last:50){totalCount nodes{state %s}}" % (COMMENT, COMMENT),
    "reviews": "id state commit{oid} " + COMMENT,
    "comments": "id " + COMMENT,
}


def die(msg, code=1):
    print("pr-review: " + msg, file=sys.stderr)
    sys.exit(code)


def gh(args, payload=None):
    p = subprocess.run(["gh"] + args, input=None if payload is None else json.dumps(payload),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    if p.returncode:
        die("gh %s failed: %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()))
    return p.stdout


def gql(query, **variables):
    return json.loads(gh(["api", "graphql", "--input", "-"], {"query": query, "variables": variables}))["data"]


def load_pr(ref):
    pr = json.loads(gh(["pr", "view", ref, "--json",
                        "number,url,state,headRefOid,headRefName,baseRefName,isCrossRepository"]))
    pr["owner"], pr["repo"] = re.match(r"https://[^/]+/([^/]+)/([^/]+)/pull/", pr["url"]).groups()
    return pr


def fetch(pr, name):
    """Every node of one of the PR's connections."""
    query = ("query($owner:String!,$repo:String!,$pr:Int!,$after:String){repository(owner:$owner,name:$repo)"
             "{pullRequest(number:$pr){%s(first:50,after:$after){pageInfo{hasNextPage endCursor} nodes{%s}}}}}"
             % (name, CONNECTIONS[name]))
    nodes, after = [], None
    while True:
        page = gql(query, owner=pr["owner"], repo=pr["repo"], pr=pr["number"], after=after)
        page = page["repository"]["pullRequest"][name]
        nodes += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        after = page["pageInfo"]["endCursor"]


def me():
    return gql("query{viewer{login}}")["viewer"]["login"]


def login(c):
    return (c["author"] or {}).get("login", "ghost")


def marked(pattern, c, viewer):
    return pattern.match(c["body"]) if login(c) == viewer else None


def source(c, viewer):
    if marked(FINDING, c, viewer):
        return "loop"
    if (c["author"] or {}).get("__typename") == "Bot":
        return "bot"
    return "member" if c["authorAssociation"] in ("OWNER", "MEMBER", "COLLABORATOR") else "outside"


def refuse_draft(reviews):
    if any(r["state"] == "PENDING" for r in reviews):
        die("the user has an unsubmitted review on this PR, and GitHub would refuse a second one or put a reply into "
            "it: ask them to submit or discard it")


def rounds(reviews, viewer):
    """[(round, reviewed commit)] of the loop's own reviews."""
    out = []
    for r in reviews:
        m = marked(ROUND, r, viewer)
        if m:
            out.append((int(m.group(1)), (r["commit"] or {}).get("oid")))
    return sorted(out, key=lambda x: x[0])


def reject_reason(c):
    return REPLY.sub("", c["body"], count=1).strip()


def cmd_open(ref):
    pr, viewer = load_pr(ref), me()
    items, waiting, rejected = [], [], []

    for t in fetch(pr, "reviewThreads"):
        first, later = t["first"]["nodes"][0], t["last"]["nodes"]
        if len(later) == t["last"]["totalCount"]:
            later = later[1:]
        # A pending comment is the user's unsubmitted draft.
        if first["state"] == "PENDING":
            continue
        later = [c for c in later if c["state"] != "PENDING"]
        item = {"id": t["id"], "from": source(first, viewer), "author": login(first), "path": t["path"],
                "line": t["line"] or t["originalLine"], "outdated": t["isOutdated"],
                "url": first["url"], "created": first["createdAt"], "body": first["body"],
                "replies": [{"author": login(c), "body": c["body"]} for c in later]}
        ours = [c for c in later if marked(REPLY, c, viewer)]
        standing = ours and marked(REPLY, ours[-1], viewer).group(1) == "rejected" and (
            t["isResolved"] or ours[-1] is later[-1])
        if standing:
            rejected.append({"finding": first["body"], "path": t["path"], "reason": reject_reason(ours[-1])})
        if not t["isResolved"]:
            # Any other answered thread is unresolved because resolving it failed.
            (waiting if standing and item["from"] in ("member", "outside") else items).append(item)

    reviews = [r for r in fetch(pr, "reviews") if r["state"] != "PENDING"]
    comments = fetch(pr, "comments")
    answers = {}
    for c in comments:
        m = marked(REPLY, c, viewer)
        if m:
            answers[m.group(2)] = (m.group(1), reject_reason(c))
    for c in reviews + comments:
        if not c["body"].strip() or marked(ROUND, c, viewer) or marked(REPLY, c, viewer):
            continue
        verdict, reason = answers.get(c["url"], (None, None))
        if verdict == "rejected":
            rejected.append({"finding": c["body"], "path": None, "reason": reason})
        if verdict is None:
            items.append({"id": c["url"], "from": source(c, viewer), "author": login(c), "path": None,
                          "line": None, "outdated": False, "url": c["url"],
                          "created": c["createdAt"], "body": c["body"], "replies": []})

    done = rounds(reviews, viewer)
    visibility = json.loads(gh(["repo", "view", "%s/%s" % (pr["owner"], pr["repo"]), "--json", "visibility"]))
    print(json.dumps({
        "number": pr["number"], "url": pr["url"], "state": pr["state"],
        "public": visibility["visibility"] == "PUBLIC", "cross_repo": pr["isCrossRepository"],
        "base": pr["baseRefName"], "branch": pr["headRefName"], "head": pr["headRefOid"],
        "last_reviewed": done[-1][1] if done else None, "next_round": done[-1][0] + 1 if done else 1,
        "open": items, "waiting": waiting, "rejected": rejected}, indent=2, ensure_ascii=False))


def diff_lines(pr):
    """{(path, side, line): hunk id} for every line GitHub takes an inline comment on."""
    pages = gh(["api", "--paginate", "--slurp",
                "repos/%s/%s/pulls/%d/files?per_page=100" % (pr["owner"], pr["repo"], pr["number"])])
    out, hunk = {}, 0
    for f in [f for page in json.loads(pages) for f in page]:
        old = new = 0
        # No patch on a binary or very large file: its findings become PR comments.
        for text in (f.get("patch") or "").split("\n"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", text)
            if m:
                old, new, hunk = int(m.group(1)), int(m.group(2)), hunk + 1
                continue
            if text[:1] in (" ", "-"):
                out[(f["filename"], "LEFT", old)] = hunk
                old += 1
            if text[:1] in (" ", "+"):
                out[(f["filename"], "RIGHT", new)] = hunk
                new += 1
    return out


def read_findings(path):
    try:
        with open(path, encoding="utf-8") as f:
            findings = json.load(f)
    except (OSError, ValueError) as e:
        die("can't read %s: %s" % (path, e), 2)
    if not isinstance(findings, list):
        die("findings must be a JSON list", 2)
    for i, f in enumerate(findings):
        where = "finding %d: " % (i + 1)
        if not isinstance(f, dict):
            die(where + "not an object", 2)
        if f.get("severity") not in SEVERITIES:
            die(where + "severity must be one of: " + ", ".join(SEVERITIES), 2)
        if not isinstance(f.get("body"), str) or not f["body"].strip():
            die(where + "body is empty", 2)
        if f.get("side", "RIGHT") not in ("LEFT", "RIGHT"):
            die(where + "side must be LEFT or RIGHT", 2)
        if not isinstance(f.get("path"), (str, type(None))):
            die(where + "path must be a string", 2)
        for key in ("line", "start_line"):
            if f.get(key) is not None and type(f[key]) is not int:
                die(where + key + " must be a number", 2)
    return findings


def cmd_post(ref, number, path):
    findings, pr, viewer = read_findings(path), load_pr(ref), me()
    head = subprocess.run(["git", "rev-parse", "HEAD"], stdout=subprocess.PIPE, encoding="utf-8").stdout.strip()
    if head != pr["headRefOid"]:
        die("local HEAD %s is not the PR's head %s: push or pull first (just after a push, GitHub can lag a few "
            "seconds)" % (head[:9], pr["headRefOid"][:9]))
    reviews = fetch(pr, "reviews")
    refuse_draft(reviews)
    last = rounds(reviews, viewer)
    want = last[-1][0] + 1 if last else 1
    if number != want:
        die("round %d can't be posted: the PR's next round is %d" % (number, want))

    lines, inline, loose = diff_lines(pr), [], []
    for f in findings:
        side, line, start = f.get("side", "RIGHT"), f.get("line"), f.get("start_line")
        body = "**review-loop (round %d): %s**\n\n%s" % (number, f["severity"], f["body"].replace("\r\n", "\n").strip())
        hunk = lines.get((f.get("path"), side, line))
        if hunk is None:
            if f.get("path"):
                body += "\n\n`%s%s`" % (f["path"], ":%d" % line if line else "")
            loose.append(body)
            continue
        comment = {"path": f["path"], "line": line, "side": side, "body": body}
        # GitHub takes a range only inside one hunk.
        if start and start < line and lines.get((f["path"], side, start)) == hunk:
            comment.update(start_line=start, start_side=side)
        inline.append(comment)

    api = "repos/%s/%s" % (pr["owner"], pr["repo"])
    # The review goes last: it is what marks the round as posted, so a rerun finishes a round that failed midway.
    posted = {c["body"].replace("\r\n", "\n") for c in fetch(pr, "comments") if login(c) == viewer} if loose else set()
    for body in loose:
        if body not in posted:
            gh(["api", "%s/issues/%d/comments" % (api, pr["number"]), "--input", "-"], {"body": body})
    count = "no findings." if not findings else "%d finding%s." % (len(findings), "s" * (len(findings) > 1))
    review = json.loads(gh(["api", "%s/pulls/%d/reviews" % (api, pr["number"]), "--input", "-"], {
        "event": "COMMENT", "commit_id": head, "comments": inline,
        "body": "**review-loop (round %d)**: %s" % (number, count)}))
    print("round %d posted: %d inline, %d as PR comments: %s" % (number, len(inline), len(loose), review["html_url"]))


def cmd_answer(ref, item, verdict, path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
    except OSError as e:
        die("can't read %s: %s" % (path, e), 2)
    if not text:
        die("the answer is empty", 2)
    mark = "**review-loop reply (%s)**" % verdict

    if "#discussion_r" in item:
        die("answer a thread by its id, not its URL", 2)
    pr, viewer = load_pr(ref), me()
    if item.startswith("https://"):
        if not item.startswith(pr["url"] + "#"):
            die("%s is not on %s" % (item, pr["url"]), 2)
        replies = [marked(REPLY, c, viewer) for c in fetch(pr, "comments")]
        there = [m.group(1) for m in replies if m and m.group(2) == item]
        if there[-1:] == [verdict]:
            print("already answered")
            return
        gh(["api", "repos/%s/%s/issues/%d/comments" % (pr["owner"], pr["repo"], pr["number"]), "--input", "-"],
           {"body": "%s to %s\n\n%s" % (mark, item, text)})
        print("answered")
        return

    thread = gql("query($id:ID!){node(id:$id){... on PullRequestReviewThread{pullRequest{url} "
                 "first:comments(first:1){nodes{%s}} last:comments(last:1){nodes{%s}}}}}" % (COMMENT, COMMENT),
                 id=item)["node"]
    if not thread:
        die("no review thread %s" % item, 2)
    if thread["pullRequest"]["url"] != pr["url"]:
        die("thread %s is on %s" % (item, thread["pullRequest"]["url"]), 2)
    refuse_draft(fetch(pr, "reviews"))
    there = marked(REPLY, thread["last"]["nodes"][0], viewer)
    if not there or there.group(1) != verdict:
        gql("mutation($id:ID!,$body:String!){addPullRequestReviewThreadReply(input:{pullRequestReviewThreadId:$id,"
            "body:$body}){comment{url}}}", id=item, body="%s\n\n%s" % (mark, text))
    if verdict == "rejected" and source(thread["first"]["nodes"][0], viewer) in ("member", "outside"):
        print("answered, left open for its author")
        return
    gql("mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}", id=item)
    print("answered and resolved")


def main(argv):
    if len(argv) == 2 and argv[0] == "open":
        cmd_open(argv[1])
    elif len(argv) == 4 and argv[0] == "post" and argv[2].isdigit():
        cmd_post(argv[1], int(argv[2]), argv[3])
    elif len(argv) == 5 and argv[0] == "answer" and argv[3] in ("fixed", "rejected"):
        cmd_answer(*argv[1:])
    else:
        die("usage:\n" + "\n".join(__doc__.split("\n")[2:5]), 2)


if __name__ == "__main__":
    main(sys.argv[1:])
