#!/usr/bin/env python3
"""
Profile dashboard card generator (flat, no effects).

Fetches public data from the GitHub GraphQL API and renders animated,
dark-themed SVG cards into ./assets. Uses only the Python standard library.

Usage:
  GH_TOKEN=... GH_LOGIN=ashim0429 python3 scripts/dashboard.py --out assets
  python3 scripts/dashboard.py --mock --out assets      # sample data, no network
"""
import argparse
import base64
import datetime as dt
import json
import math
import os
import random
import urllib.request

# --------------------------------------------------------------------------
# CONFIG — edit these to change what the cards say
# --------------------------------------------------------------------------
CONFIG = {
    "display_name": "Ashim Baral",
    "greeting": "Hi, I'm",
    "typing": [
        "Software Engineer || Automation Engineer",
        "Python · Typescript · Automation",
        "Kathmandu, Nepal",
    ],
    "chips": ["Kathmandu, Nepal", "NextJS", "Django" , "Open to collaborate"],
    "terminal": [
        ("$ ", "whoami"),
        ("", "ashim-baral"),
        ("$ ", "cat focus.txt"),
        ("", "python  · typescript · automation"),
        ("$ ", "echo $STATUS"),
        ("", "shipping something new"),
    ],
    "exclude_languages": ['PHP'],            # e.g. ["Jupyter Notebook"]
    "exclude_repos": ['rms_backend', 'vendidoor'],                # repo names to hide EVERYWHERE (projects + languages); case-insensitive, e.g. ["my-php-site"]
    "language_mode": "repos",           # "repos" = count repos by main language (detects Next.js); "bytes" = by code size
    "exclude_language_repos": [],       # repo names to leave out of the Languages bar only
    "repo_count": 4,
}

# --------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------
BG1, BG2 = "#0b1020", "#111a33"
BORDER = "#22305a"
TEXT, MUTED, DIM = "#e8eeff", "#8d9bc4", "#55618a"
CYAN, VIOLET, PINK, GREEN, AMBER = "#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#fbbf24"
SANS = "'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif"
MONO = "SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace"

BASE_CSS = f"""
text{{font-family:{SANS};fill:{TEXT}}}
.mono{{font-family:{MONO}}}
.muted{{fill:{MUTED}}} .dim{{fill:{DIM}}}
.title{{font-size:15px;font-weight:700;letter-spacing:.4px}}
.fade{{opacity:0;animation:fadeUp .8s cubic-bezier(.2,.7,.2,1) forwards}}
.grow{{transform-box:fill-box;transform-origin:left center;transform:scaleX(0);animation:grow 1.2s cubic-bezier(.2,.7,.2,1) forwards}}
.draw{{animation:draw 2.2s ease forwards}}
@keyframes fadeUp{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@keyframes grow{{to{{transform:scaleX(1)}}}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}
@keyframes pulse{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{
 .fade,.grow,.draw{{animation:none!important;opacity:1!important;transform:none!important;stroke-dashoffset:0!important}}
}}
"""


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def fmt_num(n):
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n/1000:.1f}k"
    return f"{n:,}"


def fmt_date(d):
    return d.strftime("%b %-d, %Y")


def ago(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    s = (dt.datetime.now(dt.timezone.utc) - t).total_seconds()
    for unit, size in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600)):
        if s >= size:
            return f"{int(s // size)}{unit} ago"
    return "just now"


def truncate(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def card(w, h, title, body, extra_css="", defs="", accent=CYAN):
    head = ""
    if title:
        head = (f'<g class="fade"><circle cx="28" cy="31" r="4" fill="{accent}">'
                f'<animate attributeName="opacity" values=".4;1;.4" dur="2.4s" repeatCount="indefinite"/></circle>'
                f'<text x="42" y="36" class="title">{esc(title)}</text></g>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title or CONFIG["display_name"])}">
<style>{BASE_CSS}{extra_css}</style>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG2}"/></linearGradient>
<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/><stop offset=".5" stop-color="{VIOLET}"/><stop offset="1" stop-color="{PINK}"/></linearGradient>
<linearGradient id="edge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".5" stop-color="{VIOLET}" stop-opacity=".9"/><stop offset="1" stop-color="{PINK}" stop-opacity="0"/></linearGradient>
{defs}
</defs>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="16" fill="url(#bg)" stroke="{BORDER}"/>
<rect x="40" y=".5" width="{w-80}" height="1.5" fill="url(#edge)"/>
{head}
{body}
</svg>'''


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def _norm(n):
    return str(n).strip().lower().split("/")[-1]


def excluded(name, *keys):
    return _norm(name) in {_norm(x) for k in keys for x in CONFIG[k]}


def repo_kind(r):
    """Main 'language' of a repo as (name, color); a repo depending on `next` counts as Next.js."""
    txt = ((r.get("pkg") or {}).get("text")) or ""
    if txt:
        try:
            pj = json.loads(txt)
            if "next" in {**pj.get("dependencies", {}), **pj.get("devDependencies", {})}:
                return "Next.js", "#9ca3af"
        except ValueError:
            pass
    pl = r.get("primaryLanguage")
    return (pl["name"], pl["color"] or MUTED) if pl else None


API = "https://api.github.com/graphql"

MAIN_Q = """
query($login:String!,$aff:[RepositoryAffiliation]){
  user(login:$login){
    name login avatarUrl(size:240) createdAt
    followers{totalCount}
    allRepos: repositories(ownerAffiliations:OWNER, privacy:PUBLIC){totalCount}
    repositories(ownerAffiliations:$aff, isFork:false, first:100,
                 orderBy:{field:PUSHED_AT, direction:DESC}){
      nodes{
        name description stargazerCount forkCount pushedAt isArchived isPrivate
        pkg: object(expression:"HEAD:package.json"){... on Blob{text}}
        primaryLanguage{name color}
        languages(first:10, orderBy:{field:SIZE, direction:DESC}){edges{size node{name color}}}
      }
    }
    pullRequests{totalCount}
    issues{totalCount}
    contributionsCollection{
      totalCommitContributions restrictedContributionsCount
      contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}
    }
  }
}"""

YEAR_Q = """
query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){contributionsCollection(from:$from,to:$to){
    contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}
  }}
}"""


def gql(token, query, variables):
    req = urllib.request.Request(
        API, data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-dashboard"})
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"GraphQL error: {out['errors']}")
    return out["data"]


def days_of(calendar):
    return [(d["date"], d["contributionCount"])
            for w in calendar["weeks"] for d in w["contributionDays"]]


def fetch(token, login):
    aff = [a.strip() for a in os.environ.get("REPO_AFFILIATIONS", "OWNER").split(",") if a.strip()]
    u = gql(token, MAIN_Q, {"login": login, "aff": aff})["user"]
    nodes = u["repositories"]["nodes"]
    priv = sum(1 for r in nodes if r["isPrivate"])
    print(f"[diagnostic] affiliations={aff} repos_seen={len(nodes)} private_seen={priv} public_seen={len(nodes)-priv}")
    sized = []
    for r in nodes:
        tot = sum(e["size"] for e in r["languages"]["edges"])
        top = r["languages"]["edges"][0]["node"]["name"] if r["languages"]["edges"] else "-"
        sized.append((tot, "<private>" if r["isPrivate"] else r["name"], top))
    for tot, nm, top in sorted(sized, reverse=True)[:6]:
        print(f"[diagnostic] biggest repo by code size: {nm}  {tot/1000:.0f} KB  mainly {top}")
    seen = {_norm(r["name"]) for r in nodes}
    listed = [x for k in ("exclude_repos", "exclude_language_repos") for x in CONFIG[k]]
    miss = [x for x in listed if _norm(x) not in seen]
    print(f"[diagnostic] exclude list: {len(listed)} entries, {len(listed) - len(miss)} matched a repo, {len(miss)} matched nothing"
          + (" (check spelling; use the repo name without the owner)" if miss else ""))
    kinds = {}
    for r in nodes:
        k = repo_kind(r)
        kinds[k[0] if k else "(no code)"] = kinds.get(k[0] if k else "(no code)", 0) + 1
    print("[diagnostic] repos by main language: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])))
    if priv == 0:
        print("[diagnostic] NO private repos visible: METRICS_TOKEN is missing/misnamed, lacks repo access, "
              "or your private work lives in an organisation (set REPO_AFFILIATIONS, see workflow).")
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    all_days, total_all = {}, 0
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        cal = gql(token, YEAR_Q, {"login": login, "from": start.isoformat(),
                                  "to": end.isoformat()})["user"]["contributionsCollection"]["contributionCalendar"]
        total_all += cal["totalContributions"]
        for d, c in days_of(cal):
            all_days[d] = c
    avatar = None
    try:
        with urllib.request.urlopen(u["avatarUrl"], timeout=20) as r:
            avatar = "data:image/png;base64," + base64.b64encode(r.read()).decode()
    except Exception:
        pass
    cc = u["contributionsCollection"]
    return {
        "login": u["login"], "avatar": avatar,
        "followers": u["followers"]["totalCount"],
        "repo_total": u["allRepos"]["totalCount"],
        "repos": u["repositories"]["nodes"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "year_total": cc["contributionCalendar"]["totalContributions"] + cc["restrictedContributionsCount"],
        "year_days": days_of(cc["contributionCalendar"]),
        "all_days": sorted(all_days.items()),
        "all_total": total_all,
        "first_day": created.date().isoformat(),
    }


def mock():
    """Sample data for local previews. Repo names are real; numbers are made up."""
    random.seed(7)
    today = dt.date.today()
    start = today - dt.timedelta(days=364 * 3)
    days, d = [], start
    while d <= today:
        busy = 0.55 + 0.4 * math.sin(d.toordinal() / 40)
        c = 0 if random.random() > busy else random.choice([1, 1, 2, 3, 4, 6, 8, 11])
        days.append((d.isoformat(), c))
        d += dt.timedelta(days=1)
    for i in range(9):  # make an active current streak
        days[-1 - i] = (days[-1 - i][0], max(1, days[-1 - i][1]))
    iso = lambda n: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=n)).isoformat()
    L = lambda n, c: {"name": n, "color": c}
    repos = [
        {"name": "Weather-APP", "description": "Weather app using an API.", "stargazerCount": 3,
         "pushedAt": iso(4), "isArchived": False, "isPrivate": False, "primaryLanguage": L("HTML", "#e34c26"),
         "languages": {"edges": [{"size": 9200, "node": L("HTML", "#e34c26")},
                                 {"size": 7400, "node": L("JavaScript", "#f1e05a")},
                                 {"size": 3100, "node": L("CSS", "#563d7c")}]}},
        {"name": "CourseManagementSystem", "description": None, "stargazerCount": 2,
         "pushedAt": iso(23), "isArchived": False, "isPrivate": False, "primaryLanguage": L("Java", "#b07219"),
         "languages": {"edges": [{"size": 48000, "node": L("Java", "#b07219")}]}},
        {"name": "Linear-Regression-using-python", "description": None, "stargazerCount": 1,
         "pushedAt": iso(60), "isArchived": False, "isPrivate": False, "primaryLanguage": L("Jupyter Notebook", "#DA5B0B"),
         "languages": {"edges": [{"size": 21000, "node": L("Jupyter Notebook", "#DA5B0B")}]}},
        {"name": "MergeSort-in-JAVA", "description": None, "stargazerCount": 1,
         "pushedAt": iso(95), "isArchived": False, "isPrivate": False, "primaryLanguage": L("Java", "#b07219"),
         "languages": {"edges": [{"size": 3000, "node": L("Java", "#b07219")}]}},
        {"name": "CompoundInterest-in-python", "description": None, "stargazerCount": 0,
         "pushedAt": iso(130), "isArchived": False, "isPrivate": False, "primaryLanguage": L("Python", "#3572A5"),
         "languages": {"edges": [{"size": 2500, "node": L("Python", "#3572A5")}]}},
        {"name": "laravel-playground", "description": "Learning Laravel step by step.", "stargazerCount": 0,
         "pushedAt": iso(2), "isArchived": False, "isPrivate": False, "primaryLanguage": L("PHP", "#4F5D95"),
         "languages": {"edges": [{"size": 15000, "node": L("PHP", "#4F5D95")},
                                 {"size": 6000, "node": L("Blade", "#f7523f")}]}},
    ]
    repos += [
        {"name": "private-1", "description": None, "stargazerCount": 0, "pushedAt": iso(1), "isArchived": False,
         "isPrivate": True, "primaryLanguage": L("Python", "#3572A5"),
         "languages": {"edges": [{"size": 140000, "node": L("Python", "#3572A5")},
                                 {"size": 9000, "node": L("Jupyter Notebook", "#DA5B0B")}]}},
        {"name": "private-2", "description": None, "stargazerCount": 0, "pushedAt": iso(3), "isArchived": False,
         "isPrivate": True, "pkg": {"text": '{"dependencies":{"next":"14.0.0","react":"18"}}'}, "primaryLanguage": L("TypeScript", "#3178c6"),
         "languages": {"edges": [{"size": 125000, "node": L("TypeScript", "#3178c6")},
                                 {"size": 12000, "node": L("CSS", "#563d7c")},
                                 {"size": 5000, "node": L("JavaScript", "#f1e05a")}]}},
    ]
    year_days = days[-371:]
    return {"login": "ashim0429", "avatar": None, "followers": 18, "repo_total": 24,
            "repos": repos, "prs": 12, "issues": 5,
            "year_total": sum(c for _, c in year_days), "year_days": year_days,
            "all_days": days, "all_total": sum(c for _, c in days),
            "first_day": days[0][0]}


# --------------------------------------------------------------------------
# Derived stats
# --------------------------------------------------------------------------
def streaks(days):
    days = [(dt.date.fromisoformat(d), c) for d, c in days]
    today = dt.date.today()
    days = [x for x in days if x[0] <= today]
    longest, best_range, run, run_start = 0, None, 0, None
    for d, c in days:
        if c > 0:
            run_start = d if run == 0 else run_start
            run += 1
            if run > longest:
                longest, best_range = run, (run_start, d)
        else:
            run = 0
    cur, i = 0, len(days) - 1
    if i >= 0 and days[i][1] == 0:   # today not finished yet
        i -= 1
    cur_end = days[i][0] if i >= 0 else today
    while i >= 0 and days[i][1] > 0:
        cur += 1
        i -= 1
    cur_start = days[i + 1][0] if cur else None
    return cur, (cur_start, cur_end), longest, best_range


def weekly(days):
    weeks = [sum(c for _, c in days[i:i + 7]) for i in range(0, len(days), 7)]
    starts = [dt.date.fromisoformat(days[i][0]) for i in range(0, len(days), 7)]
    return weeks[-52:], starts[-52:]


def languages(repos):
    totals, colors = {}, {}
    for r in repos:
        if excluded(r["name"], "exclude_repos", "exclude_language_repos"):
            continue
        if CONFIG["language_mode"] == "repos":
            k = repo_kind(r)
            if k:
                totals[k[0]] = totals.get(k[0], 0) + 1
                colors[k[0]] = k[1]
            continue
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n in CONFIG["exclude_languages"]:
                continue
            totals[n] = totals.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or MUTED
    s = sum(totals.values()) or 1
    items = sorted(totals.items(), key=lambda x: -x[1])
    top = items[:7]
    rest = sum(v for _, v in items[7:])
    out = [(n, v / s * 100, colors[n]) for n, v in top]
    if rest:
        out.append(("Other", rest / s * 100, DIM))
    return out



# --------------------------------------------------------------------------
# Flat dashboard cards (light + dark)
# --------------------------------------------------------------------------
PROFILE = {
    "name": "Ashim Baral",
    "role": "Python & Next.js developer",
    "location": "Kathmandu, Nepal",
    "chips": ["Python · TypeScript · Next.js", "Open to collaborate"],
}
THEMES = {
    "dark":  dict(bg="#0d1117", panel="#161b22", border="#30363d", text="#e6edf3", muted="#8b949e",
                  accent="#4493f8", tint="#12233f",
                  lv=["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]),
    "light": dict(bg="#ffffff", panel="#f6f8fa", border="#d0d7de", text="#1f2328", muted="#656d76",
                  accent="#0969da", tint="#ddf4ff",
                  lv=["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def shell(w, h, t, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}"><defs>{defs}</defs><rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="8" '
            f'fill="{t["bg"]}" stroke="{t["border"]}"/>{body}</svg>')


def title(t, x, text, right=None, w=0):
    s = f'<text x="{x}" y="34" font-size="14" font-weight="600" fill="{t["text"]}">{esc(text)}</text>'
    if right:
        s += f'<text x="{w-24}" y="34" font-size="12" text-anchor="end" fill="{t["muted"]}">{esc(right)}</text>'
    return s


def level(c, mx):
    if c <= 0:
        return 0
    q = c / max(mx, 1)
    return 1 if q <= .25 else 2 if q <= .5 else 3 if q <= .75 else 4


def render_header(data, t):
    W, H = 830, 150
    name = PROFILE["name"]
    ini = "".join(w[0] for w in name.split()[:2]).upper()
    if data.get("avatar"):
        av = (f'<image href="{data["avatar"]}" x="-40" y="-40" width="80" height="80" clip-path="url(#av)"/>'
              f'<circle r="40" fill="none" stroke="{t["border"]}" stroke-width="1.5"/>')
    else:
        av = (f'<circle r="40" fill="{t["tint"]}" stroke="{t["accent"]}" stroke-width="1.5"/>'
              f'<text y="9" text-anchor="middle" font-size="26" font-weight="700" fill="{t["accent"]}">{esc(ini)}</text>')
    chips, x = [], 0
    for c in PROFILE["chips"]:
        w = 24 + len(c) * 6.8
        chips.append(f'<rect x="{x:.0f}" y="0" width="{w:.0f}" height="26" rx="13" fill="{t["panel"]}" stroke="{t["border"]}"/>'
                     f'<text x="{x+w/2:.0f}" y="17.5" font-size="12" text-anchor="middle" fill="{t["muted"]}">{esc(c)}</text>')
        x += w + 8
    body = (f'<g clip-path="url(#card)"><rect x="0" y="0" width="5" height="{H}" fill="{t["accent"]}"/></g>'
            f'<g transform="translate(78,75)">{av}</g>'
            f'<text x="140" y="64" font-size="30" font-weight="700" fill="{t["text"]}">{esc(name)}</text>'
            f'<text x="140" y="90" font-size="15" fill="{t["muted"]}">{esc(PROFILE["role"])} · {esc(PROFILE["location"])}</text>'
            f'<g transform="translate(140,104)">{"".join(chips)}</g>'
            f'<text x="{W-28}" y="40" font-size="13" text-anchor="end" fill="{t["muted"]}">@{esc(data["login"])}</text>')
    defs = f'<clipPath id="av"><circle r="40"/></clipPath><clipPath id="card"><rect width="{W}" height="{H}" rx="8"/></clipPath>'
    return shell(W, H, t, body, defs)


def render_tiles(data, t):
    W, H = 830, 100
    cur, _, longest, _ = streaks(data["all_days"])
    items = [("Contributions", fmt_num(data["year_total"]), "past year"),
             ("Current streak", f"{cur}d", "consecutive days"),
             ("Longest streak", f"{longest}d", "all time"),
             ("Repositories", str(data["repo_total"]), "public"),
             ("Pull requests", str(data["prs"]), "all time"),
             ("Followers", str(data["followers"]), "on GitHub")]
    cw = (W - 24) / len(items)
    out = []
    for i, (lab, val, sub) in enumerate(items):
        x = 12 + i * cw
        if i:
            out.append(f'<line x1="{x:.1f}" y1="22" x2="{x:.1f}" y2="{H-22}" stroke="{t["border"]}"/>')
        out.append(f'<text x="{x+16:.1f}" y="34" font-size="12" fill="{t["muted"]}">{lab}</text>'
                   f'<text x="{x+16:.1f}" y="64" font-size="26" font-weight="700" fill="{t["text"]}">{val}</text>'
                   f'<text x="{x+16:.1f}" y="82" font-size="11" fill="{t["muted"]}">{sub}</text>')
    return shell(W, H, t, "".join(out))


def render_activity(data, t):
    W, H = 830, 200
    days = data["year_days"][-371:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7
    cells = [None] * pad + days
    nz = sorted(c for _, c in days if c)
    mx = nz[max(int(len(nz) * .9) - 1, 0)] if nz else 1
    x0, y0, s, g = 56, 66, 11, 3
    out, last_m = [], None
    for i, cell in enumerate(cells):
        col, row = divmod(i, 7)
        if cell is None:
            continue
        d, c = cell
        x, y = x0 + col * (s + g), y0 + row * (s + g)
        out.append(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="2" fill="{t["lv"][level(c, mx)]}"/>')
        dd = dt.date.fromisoformat(d)
        if row == 0 and dd.month != last_m:
            if dd.day <= 7 and col < 50:      # skip the partial first month so labels never overlap
                out.append(f'<text x="{x}" y="{y0-8}" font-size="11" fill="{t["muted"]}">{dd.strftime("%b")}</text>')
            last_m = dd.month
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{x0-8}" y="{y0 + r*(s+g) + 10}" font-size="10" text-anchor="end" fill="{t["muted"]}">{lab}</text>')
    ly = H - 24
    leg = f'<text x="{W-24-5*13-34}" y="{ly+9}" font-size="10" fill="{t["muted"]}" text-anchor="end">Less</text>'
    for i, col in enumerate(t["lv"]):
        leg += f'<rect x="{W-24-5*13-26+i*13}" y="{ly}" width="11" height="11" rx="2" fill="{col}"/>'
    leg += f'<text x="{W-24}" y="{ly+9}" font-size="10" fill="{t["muted"]}" text-anchor="end">More</text>'
    head = title(t, 24, "Contribution activity", f'{fmt_num(data["year_total"])} in the last year', W)
    return shell(W, H, t, head + "".join(out) + leg)


def render_languages(data, t):
    W, H = 410, 236
    langs = languages(data["repos"])
    bx, bw, by = 24, W - 48, 52
    segs, x = [], bx
    for n, p, c in langs:
        w = bw * p / 100
        segs.append(f'<rect x="{x:.2f}" y="{by}" width="{w:.2f}" height="8" fill="{c}"/>')
        x += w
    rows = []
    for i, (n, p, c) in enumerate(langs[:6]):
        y = 92 + i * 24
        rows.append(f'<circle cx="29" cy="{y-4}" r="5" fill="{c}"/>'
                    f'<text x="44" y="{y}" font-size="13" fill="{t["text"]}">{esc(truncate(n, 22))}</text>'
                    f'<text x="{W-24}" y="{y}" font-size="13" text-anchor="end" fill="{t["muted"]}">{p:.1f}%</text>')
    clip = f'<clipPath id="r"><rect x="{bx}" y="{by}" width="{bw}" height="8" rx="4"/></clipPath>'
    cap = "by repo count" if CONFIG["language_mode"] == "repos" else "by code size"
    if any(r.get("isPrivate") for r in data["repos"]):
        cap += " · incl. private"
    body = title(t, 24, "Languages", cap, W) + f'<g clip-path="url(#r)">{"".join(segs)}</g>' + "".join(rows)
    return shell(W, H, t, body, clip)


def render_repos(data, t):
    W, H = 410, 236
    repos = [r for r in data["repos"] if not r["isArchived"] and not r.get("isPrivate") and not excluded(r["name"], "exclude_repos")
             and r["name"].lower() != data["login"].lower()][:4]
    rows = []
    for i, r in enumerate(repos):
        y = 52 + i * 44
        lang = r.get("primaryLanguage") or {"name": "", "color": t["muted"]}
        desc = truncate(r.get("description") or f"Updated {ago(r['pushedAt'])}", 40)
        if i:
            rows.append(f'<line x1="24" y1="{y-6}" x2="{W-24}" y2="{y-6}" stroke="{t["border"]}"/>')
        rows.append(f'<text x="24" y="{y+12}" font-size="13" font-weight="600" fill="{t["accent"]}">{esc(truncate(r["name"], 30))}</text>'
                    f'<text x="24" y="{y+29}" font-size="11.5" fill="{t["muted"]}">{esc(desc)}</text>')
        if lang["name"]:
            ln = truncate(lang["name"], 11)
            rows.append(f'<circle cx="{W-24-len(ln)*7-14:.1f}" cy="{y+8}" r="4.5" fill="{lang["color"] or t["muted"]}"/>'
                        f'<text x="{W-24}" y="{y+12}" font-size="11.5" text-anchor="end" fill="{t["muted"]}">{esc(ln)}</text>')
    return shell(W, H, t, title(t, 24, "Recent projects", "latest pushes", W) + "".join(rows))


CARDS = (("header", render_header), ("tiles", render_tiles), ("activity", render_activity),
         ("languages", render_languages), ("repos", render_repos))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="assets")
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    if a.mock:
        data = mock()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Set GH_TOKEN (or run with --mock)")
        data = fetch(token, os.environ.get("GH_LOGIN", "ashim0429"))
    os.makedirs(a.out, exist_ok=True)
    for theme, t in THEMES.items():
        for name, fn in CARDS:
            with open(os.path.join(a.out, f"{name}-{theme}.svg"), "w", encoding="utf-8") as f:
                f.write(fn(data, t))
    print("cards written to", a.out)


if __name__ == "__main__":
    main()