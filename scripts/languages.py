"""Aggregate GitHub Linguist byte counts for owned, public, non-fork repositories."""
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

DEST = Path(__file__).resolve().parents[1] / "assets" / "languages.svg"
COLORS = ("#aad7e3", "#83b5ce", "#629cbd", "#507f9d", "#42667e", "#314e65")


def read_api(url):
    headers = {"User-Agent": "profile-language-drawing", "Accept": "application/vnd.github+json"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def totals():
    languages = Counter()
    page = 1
    while True:
        repos = read_api(f"https://api.github.com/users/boshinomikoto/repos?per_page=100&page={page}")
        for repo in repos:
            if not repo["fork"]:
                languages.update(read_api(repo["languages_url"]))
        if len(repos) < 100:
            return languages
        page += 1


def render(languages):
    ranked = languages.most_common(5)
    total = sum(languages.values())
    other = total - sum(count for _, count in ranked)
    if other:
        ranked.append(("Other", other))
    parts = ['''<svg xmlns="http://www.w3.org/2000/svg" width="960" height="163" viewBox="0 0 960 163">
<title>Language share by bytes across public non-fork repositories</title>
<style>
@keyframes draw {0% {transform:scaleX(0)} 32%,100% {transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){.reveal{animation:draw 8s cubic-bezier(.22,.6,.32,1) infinite;transform-origin:35px 0}}
</style>
<defs><clipPath id="draw"><rect class="reveal" x="35" y="54" width="890" height="18"/></clipPath></defs>
<rect width="960" height="163" fill="#101421"/>
<g font-family="Segoe UI, Arial, sans-serif" fill="#c4d9df"><text x="35" y="34" font-size="23">Languages / public repositories</text>
<rect x="35" y="54" width="890" height="18" fill="#182f40"/>''']
    x = 35
    for index, (name, count) in enumerate(ranked):
        width = 890 * count / total
        color = COLORS[index]
        label_x, label_y = 35 + (index % 3) * 297, 105 + (index // 3) * 29
        parts.append(f'<rect clip-path="url(#draw)" x="{x:.3f}" y="54" width="{width:.3f}" height="18" fill="{color}"/>')
        parts.append(f'<rect x="{label_x}" y="{label_y-10}" width="10" height="10" fill="{color}"/><text x="{label_x+19}" y="{label_y}" font-size="19">{escape(name)}  {100*count/total:.1f}%</text>')
        x += width
    if not ranked:
        parts.append('<text x="35" y="105">No public language data</text>')
    return "\n".join(parts + ["</g></svg>"])


if __name__ == "__main__":
    DEST.write_text(render(totals()), encoding="utf-8")
