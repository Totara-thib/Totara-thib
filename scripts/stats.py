"""Render the profile stats card (stats.svg) from the GitHub GraphQL API.

Runs in the profile repo's own workflow, so the card never depends on a
third-party server that can be paused or rate limited.
Usage: GITHUB_TOKEN=... python3 scripts/stats.py <login> <out.svg>
"""
import json
import os
import re
import sys
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    contributionsCollection { totalCommitContributions restrictedContributionsCount }
    pullRequests { totalCount }
    merged: pullRequests(states: MERGED) { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
  }
}
"""


def gql(token, variables):
    return post(token, QUERY, variables)["user"]


def post(token, query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


SEARCH = """
query($q: String!, $after: String) {
  search(query: $q, type: ISSUE, first: 100, after: $after) {
    nodes { ... on PullRequest { title repository { nameWithOwner } } }
    pageInfo { hasNextPage endCursor }
  }
}
"""

# A merged PR counts as CI/CD hardening when its title is about tokens,
# pinning, locking, secrets, workflow injection or the Plumber check.
HARDENING = re.compile(
    r"token|lock|pin|plumber|workflow|action|permission|secret|digest|checkout"
    r"|archived|scope|harden|injection|interpolat|pull_request_target|\bci\b",
    re.IGNORECASE,
)
# Our own and our former company's repositories are not "projects hardened".
EXCLUDED_OWNERS = {"getplumber", "r2devops"}


def hardened_projects(token, login):
    q = f"author:{login} is:pr is:merged -user:{login} " + " ".join(f"-user:{o}" for o in EXCLUDED_OWNERS)
    repos, after = set(), None
    while True:
        page = post(token, SEARCH, {"q": q, "after": after})["search"]
        for pr in page["nodes"]:
            if pr and HARDENING.search(pr["title"]):
                repos.add(pr["repository"]["nameWithOwner"].lower())
        if not page["pageInfo"]["hasNextPage"]:
            return len(repos)
        after = page["pageInfo"]["endCursor"]


def fetch(token, login):
    user = gql(token, {"login": login})
    cc = user["contributionsCollection"]
    return user["name"] or login, [
        ("Project CI/CD hardened", hardened_projects(token, login)),
        ("Commits (last 12 months)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
        ("Pull requests", user["pullRequests"]["totalCount"]),
        ("Pull requests merged", user["merged"]["totalCount"]),
        ("Issues", user["issues"]["totalCount"]),
        ("Contributed to (last year)", user["repositoriesContributedTo"]["totalCount"]),
    ]


def render(name, rows):
    bg, title, accent, text = "#2b2d42", "#4a90d9", "#4a90d9", "#c9d1d9"
    row_h, top = 30, 62
    height = top + row_h * len(rows) + 10
    lines = []
    for i, (label, value) in enumerate(rows):
        y = top + i * row_h
        lines.append(
            f'<circle cx="32" cy="{y - 5}" r="4" fill="{accent}"/>'
            f'<text x="46" y="{y}" fill="{text}" font-size="14">{escape(label)}:</text>'
            f'<text x="420" y="{y}" fill="{text}" font-size="14" font-weight="700" text-anchor="end">{value:,}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="450" height="{height}" viewBox="0 0 450 {height}" '
        f'role="img" aria-label="{escape(name)}\'s GitHub stats">'
        f'<g font-family="Segoe UI, Ubuntu, Helvetica, Arial, sans-serif">'
        f'<rect width="450" height="{height}" rx="6" fill="{bg}"/>'
        f'<text x="25" y="34" fill="{title}" font-size="18" font-weight="600">{escape(name)}\'s GitHub Stats</text>'
        + "".join(lines)
        + "</g></svg>\n"
    )


def main():
    login, out = sys.argv[1], sys.argv[2]
    name, rows = fetch(os.environ["GITHUB_TOKEN"], login)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(name, rows))
    for label, value in rows:
        print(f"{label}: {value}")


if __name__ == "__main__":
    main()
