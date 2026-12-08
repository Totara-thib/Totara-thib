"""Render the profile stats card (stats.svg) from the GitHub GraphQL API.

Runs in the profile repo's own workflow, so the card never depends on a
third-party server that can be paused or rate limited.
Usage: GITHUB_TOKEN=... python3 scripts/stats.py <login> <out.svg>
"""
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    contributionsCollection { totalCommitContributions restrictedContributionsCount }
    pullRequests { totalCount }
    merged: pullRequests(states: MERGED) { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes { stargazerCount }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def gql(token, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


def fetch(token, login):
    stars, after, user = 0, None, None
    while True:
        page = gql(token, {"login": login, "after": after})
        user = user or page
        repos = page["repositories"]
        stars += sum(n["stargazerCount"] for n in repos["nodes"])
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]
    cc = user["contributionsCollection"]
    return user["name"] or login, [
        ("Total stars earned", stars),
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
