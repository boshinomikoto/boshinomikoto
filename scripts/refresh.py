"""Refresh profile cards using public GitHub data. No third-party widgets."""
from collections import Counter
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import textwrap
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import calendar_plot
import languages

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USER = "boshinomikoto"
API = "https://api.github.com"
FEATURED = {"CosmoRunnerSFML", "MDLViewer", "cross-platform-mini-shell", USER}
GRAPH_QUERY = """
query($login:String!){
  user(login:$login){
    contributionsCollection {
      totalCommitContributions totalPullRequestReviewContributions
    }
    repositoriesContributedTo(first:1,includeUserRepositories:false,privacy:PUBLIC){totalCount}
    repositoryDiscussionComments(first:1,onlyAnswers:true){totalCount}
  }
}
"""


class DayCounts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}
        self.counts = {}
        self.day = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "td" and "data-date" in data:
            self.ids[data["id"]] = date.fromisoformat(data["data-date"])
        if tag == "tool-tip":
            self.day = self.ids.get(data.get("for"))

    def handle_data(self, text):
        if self.day is not None:
            match = re.search(r"(No|[\d,]+) contributions? on", text)
            if match:
                count = match[1].replace(",", "")
                self.counts[self.day] = 0 if count == "No" else int(count)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.day = None


def graph_metrics(token):
    body = json.dumps({"query": GRAPH_QUERY, "variables": {"login": USER}}).encode()
    request = Request(f"{API}/graphql", data=body, headers={
        "Authorization": f"Bearer {token}", "User-Agent": "profile-refresh", "Content-Type": "application/json"})
    with urlopen(request, timeout=35) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError("Cannot read GitHub GraphQL metrics: " + str([e["message"] for e in data["errors"]]))
    u = data["data"]["user"]
    c = u["contributionsCollection"]
    return [("Commit contributions · 12 mo", c["totalCommitContributions"]),
            ("PR reviews · 12 mo", c["totalPullRequestReviewContributions"]),
            ("Contributed repos · other owners", u["repositoriesContributedTo"]["totalCount"]),
            ("Accepted discussion answers", u["repositoryDiscussionComments"]["totalCount"])]


def search_count(endpoint, query):
    data = languages.read_api(f"{API}/search/{endpoint}?" + urlencode({"q": query, "per_page": 1}))
    if data.get("incomplete_results"):
        raise RuntimeError("GitHub returned an incomplete search")
    return data["total_count"]


def stat_card(title, rows):
    """Set each panel on the same canvas, even when authenticated metrics arrive."""
    content = [f'<svg xmlns="http://www.w3.org/2000/svg" width="445" height="320" viewBox="0 0 445 320"><title>{escape(title)}</title>',
               '<style>@keyframes enter{from{opacity:.15;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}@media(prefers-reduced-motion:no-preference){.metric{animation:enter .65s ease-out backwards}}</style>',
               '<rect x="1" y="1" width="443" height="318" rx="12" fill="#131725" stroke="#383c53"/>',
               '<g font-family="Segoe UI,Arial,sans-serif">',
               f'<text x="24" y="42" font-family="Georgia,serif" font-style="italic" fill="#e4e4f6" font-size="27">{escape(title)}</text>',
               '<path d="M24 59h397" stroke="#35394f"/>']
    large = len(rows) <= 3
    for i, (label, value) in enumerate(rows):
        content.append(f'<g class="metric" style="animation-delay:{i*.07:.2f}s">')
        if large:
            y = 78 + i * (220 / len(rows))
            content.append(f'<text x="24" y="{y+49:.1f}" fill="#e6eafa" font-size="52" font-weight="600">{value:,}</text>'
                           f'<text x="25" y="{y+74:.1f}" fill="#bec5dc" font-size="18">{escape(label)}</text>')
        else:
            y = 95 + i * (196 / (len(rows)-1))
            content.append(f'<text x="24" y="{y:.1f}" fill="#c5c9dc" font-size="18">{escape(label)}</text>'
                           f'<text x="420" y="{y:.1f}" text-anchor="end" fill="#edf0ff" font-size="23" font-weight="600">{value:,}</text>')
        content.append('</g>')
    return "".join(content + ['</g></svg>'])


def repo_card(repo):
    name = repo["name"]
    title = textwrap.shorten(name.replace("-", " "), width=40, placeholder="…") if len(name)>38 else name
    if title == "…":
        title = name[:35]+"…"
    desc = repo.get("description")
    lines = textwrap.wrap(desc, width=44, max_lines=2, placeholder="…") if desc else []
    meta = repo.get("language") or "Repository"
    if repo["archived"]:
        meta += " · Archived"
    if not lines:
        lines = ["Updated " + repo["pushed_at"][:10]]
    title_size = 24 if len(title)<28 else 19
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="445" height="136" viewBox="0 0 445 136">
<title>{escape(name)}</title><rect x="1" y="1" width="443" height="134" rx="12" fill="#121521" stroke="#35394d"/>
<g font-family="Segoe UI,Arial,sans-serif"><text x="19" y="34" fill="#d3d8f3" font-weight="600" font-size="{title_size}">{escape(title)}</text>''' + "".join(f'<text x="19" y="{61+20*i}" fill="#c2d0e1" font-size="16">{escape(s)}</text>' for i,s in enumerate(lines)) + f'''<circle cx="23" cy="111" r="4" fill="#adbce7"/><text x="35" y="117" fill="#a8adc3" font-size="16">{escape(meta)}</text><text x="424" y="117" text-anchor="end" fill="#a8adc3" font-size="16">☆ {repo["stargazers_count"]}  ·  Forks {repo["forks_count"]}</text></g></svg>'''


def update():
    repos = []
    page = 1
    while True:
        batch = languages.read_api(f"{API}/users/{USER}/repos?per_page=100&page={page}")
        repos.extend(batch)
        if len(batch)<100:
            break
        page += 1
    profile = languages.read_api(f"{API}/users/{USER}")
    with urlopen(Request(f"https://github.com/users/{USER}/contributions", headers={"User-Agent":"profile-refresh"}), timeout=35) as r:
        calendar = r.read().decode()
    counter = DayCounts()
    counter.feed(calendar)
    counts = counter.counts
    if len(counts) < 350 or len(counts) != len(counter.ids):
        raise ValueError("GitHub calendar is incomplete")
    days = sorted(counts)
    longest = run = 0
    for day in days:
        run = run+1 if counts[day] else 0
        longest = max(run,longest)
    end = days[-1] if counts[days[-1]] else days[-1]-timedelta(days=1)
    current = 0
    while counts.get(end,0):
        current += 1
        end -= timedelta(days=1)
    past_year = days[-1]-timedelta(days=364)
    indexed = search_count("commits",f"author:{USER} author-date:{past_year.isoformat()}..{days[-1].isoformat()}")
    prs = search_count("issues",f"author:{USER} type:pr")
    issues = search_count("issues",f"author:{USER} type:issue")
    name = "Public profile"
    overview = [("Public repositories",len(repos)),("Stars received",sum(r["stargazers_count"] for r in repos)),
                ("Forks received",sum(r["forks_count"] for r in repos)),("Followers",profile["followers"]),
                ("Following",profile["following"]),("Public gists",profile["public_gists"])]
    contributions = [("Contributions · calendar", sum(counts.values())),("Active days · calendar", sum(v>0 for v in counts.values())),
                ("Current streak · days",current),("Longest streak · calendar days",longest),
                ("Pull requests opened",prs),("Issues opened",issues)]
    extended = [("Indexed commits · 12 mo",indexed)]
    if token := os.getenv("GITHUB_TOKEN"):
        extended.extend(graph_metrics(token))
    extended.append(("PRs reviewed · other authors", search_count("issues", f"type:pr reviewed-by:{USER} -author:{USER}")))
    merged = search_count("issues", f"type:pr author:{USER} is:merged")
    opened = search_count("issues", f"type:pr author:{USER} is:open")
    pull_requests = [("Opened", prs), ("Merged", merged), ("Open now", opened),
                     ("Closed without merging", prs - merged - opened)]
    data = Counter()
    for repo in repos:
        if not repo["fork"]:
            data.update(languages.read_api(repo["languages_url"]))
    charts = {"assets/stats-profile.svg":stat_card(name,overview),"assets/stats-activity.svg":stat_card("Contributions",contributions),
              "assets/stats-pr.svg":stat_card("Pull requests",pull_requests),
              "assets/stats-code.svg":stat_card("Code & collaboration",extended),
              "assets/activity.svg":calendar_plot.render(calendar),"assets/languages.svg":languages.render(data)}
    cards = []
    for repo in sorted(repos,key=lambda r:r["pushed_at"],reverse=True):
        if repo["name"] in FEATURED:
            continue
        path = f'assets/repos/{repo["name"]}.svg'
        charts[path] = repo_card(repo)
        cards.append(f'<a href="{escape(repo["html_url"])}"><img width="390" src="{escape(path)}" alt="{escape(repo["name"])}" /></a>')
    readme_path = ROOT/"README.md"
    old = readme_path.read_text(encoding="utf-8")
    start,stop = "<!-- repos:start -->","<!-- repos:end -->"
    if old.count(start)!=1 or old.count(stop)!=1:
        raise ValueError("Missing or ambiguous repository section markers")
    before,after = old.split(start)[0], old.split(stop)[1]
    new = before+start+"\n<p>\n"+"\n".join(cards)+"\n</p>\n"+stop+after
    for path,svg in charts.items():
        (ROOT/path).write_text(svg,encoding="utf-8")
    for stale in (ASSETS/"repos").glob("*.svg"):
        if stale.relative_to(ROOT).as_posix() not in charts:
            stale.unlink()
    readme_path.write_text(new,encoding="utf-8")


if __name__ == "__main__":
    update()
