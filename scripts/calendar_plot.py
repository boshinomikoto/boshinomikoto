"""Render the public GitHub contribution calendar as an isometric pen plot."""
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

DEST = Path(__file__).resolve().parents[1] / "assets" / "activity.svg"


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "td" and "data-date" in data and "data-level" in data:
            self.days[date.fromisoformat(data["data-date"])] = int(data["data-level"])


def render(page):
    calendar = Calendar()
    calendar.feed(page)
    days = calendar.days
    ordered = sorted(days)
    if not 350 <= len(days) <= 380 or any(v not in range(5) for v in days.values()):
        raise ValueError("Incomplete contribution calendar")
    first, last = ordered[0], ordered[-1]
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    last_week = (last - start).days // 7
    parts = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="239" viewBox="0 0 960 239">
<title>GitHub contributions from {first} to {last}</title>
<style>
@keyframes sweep {{ from {{ transform:translate(0,0) }} to {{ transform:translate({last_week*16}px,{-last_week*1.35:.2f}px) }} }}
@keyframes ink {{ 0%,7%,100% {{fill:var(--tone)}} 2%,4% {{fill:#7cd6fa}} }}
.scanner {{display:none}}
@media (prefers-reduced-motion:no-preference) {{
.scanner {{display:inline; animation:sweep 10s linear infinite}}
.roof {{animation:ink 10s linear var(--delay) infinite}}
}}
</style>
<defs><pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="4" fill="#21445c"/><path d="M0 4 4 0" stroke="#99c2ce" stroke-width=".8"/></pattern></defs>
<rect width="960" height="239" fill="#0c2033"/>
<g stroke-linejoin="round" stroke-width=".8">"""]
    # Draw the back rows first so raised cells occlude the rows behind them.
    for day in sorted(days, key=lambda d: ((d.weekday()+1)%7, -d.toordinal())):
        week, row = divmod((day-start).days, 7)
        x, y = 39 + week*16 + row*6, 134 - week*1.35 + row*8
        level = days[day]
        h = (0, 5, 12, 21, 34)[level]
        top = ("#102638", "#557f97", "#81a9bc", "#a7cbd6", "#d4e6e7")[level]
        parts.append(f'<g transform="translate({x} {y:.2f})" stroke="{("#4a697b" if level == 0 else "#bad2da")}">')
        if h:
            parts.append(f'<path d="M0 {-h}l5 6v{h}l-5-6Z" fill="#25435a"/><path d="M5 {6-h}l13-1v{h}L5 6Z" fill="url(#hatch)"/>')
        delay = 10 * week / last_week - 10
        parts.append(f'<path class="roof" style="--tone:{top};--delay:{delay:.3f}s" d="M0 {-h}l13-1 5 6-13 1Z" fill="{top}"/></g>')
    parts.append(f'</g><g class="scanner" fill="none" stroke="#84d5ef" stroke-width="1.5"><path d="m34 127 3 4 4-5m39 66 5 5 4-6"/></g><path d="M35 203h890" stroke="#547286"/><g fill="#bfd1d8" font-family="monospace" font-size="12"><text x="35" y="224">{first}</text><text x="925" y="224" text-anchor="end">{last}</text></g></svg>')
    return "\n".join(parts)


if __name__ == "__main__":
    request = Request("https://github.com/users/boshinomikoto/contributions", headers={"User-Agent": "profile-calendar"})
    with urlopen(request, timeout=30) as response:
        diagram = render(response.read().decode("utf-8"))
    DEST.write_text(diagram, encoding="utf-8")
