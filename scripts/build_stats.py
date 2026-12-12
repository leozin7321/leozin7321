"""Gera stats.svg (commits, sequências, contribuições e linguagens) com a identidade do portfólio.

Uso no GitHub Actions:
    GH_TOKEN=... python scripts/build_stats.py --user leozin7321 --out dist/stats.svg
Prévia local com dados já coletados:
    python scripts/build_stats.py --data dados.json --out stats.svg
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import C, MONO, SANS, EASE, esc, f, font_css, kicker, live_dot, width  # noqa: E402

API = "https://api.github.com/graphql"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
IGNORAR_LINGUAGENS = {"Jupyter Notebook"}


# ------------------------------------------------------------------ coleta
class ApiError(RuntimeError):
    pass


def gql(token, query, **variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise ApiError(f"Erro da API do GitHub: {body['errors']}")
    return body["data"]


Q_YEAR = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
  contributionsCollection(from:$from,to:$to){totalCommitContributions totalPullRequestContributions
    contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""

Q_USER = """query($login:String!){user(login:$login){createdAt}}"""

Q_REPOS = """query($login:String!,$after:String){user(login:$login){
  repositories(first:100,after:$after,isFork:false,ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){
    totalCount pageInfo{hasNextPage endCursor}
    nodes{isPrivate languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""


def fetch(user, token):
    now = dt.datetime.now(dt.timezone.utc)
    created = dt.datetime.fromisoformat(gql(token, Q_USER, login=user)["user"]["createdAt"].replace("Z", "+00:00"))
    days, commits_total, commits_year, prs = {}, 0, 0, 0
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        cc = gql(token, Q_YEAR, login=user, **{"from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]
        commits_total += cc["totalCommitContributions"]
        prs += cc["totalPullRequestContributions"]
        if year == now.year:
            commits_year = cc["totalCommitContributions"]
        for w in cc["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = days.get(d["date"], 0) + d["contributionCount"]

    langs, repos, private_seen, after = {}, 0, False, None
    q_repos = Q_REPOS
    while True:
        try:
            r = gql(token, q_repos, login=user, after=after)["user"]["repositories"]
        except ApiError:
            if "ORGANIZATION_MEMBER" not in q_repos:
                raise
            # sem permissão para repositórios de organizações: usa só os próprios
            q_repos = Q_REPOS.replace("[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]", "[OWNER]")
            langs, repos, private_seen, after = {}, 0, False, None
            continue
        repos = r["totalCount"]
        for n in r["nodes"]:
            private_seen |= n["isPrivate"]
            for e in n["languages"]["edges"]:
                langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
        if not r["pageInfo"]["hasNextPage"]:
            break
        after = r["pageInfo"]["endCursor"]

    return {
        "user": user,
        "created": created.date().isoformat(),
        "today": now.date().isoformat(),
        "days": days,
        "commits_total": commits_total,
        "commits_year": commits_year,
        "prs": prs,
        "repos": repos,
        "languages": langs,
        "includes_private": private_seen,
    }


# ------------------------------------------------------------------ cálculo
def streaks(days, today):
    d0 = dt.date.fromisoformat(today)
    best = run = 0
    for k in sorted(days):
        run = run + 1 if days[k] > 0 else 0
        best = max(best, run)
    cur, d = 0, d0
    if days.get(d.isoformat(), 0) == 0:  # hoje ainda pode não ter contribuição
        d -= dt.timedelta(days=1)
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    return cur, best


def num_pt(n):
    return f"{n:,}".replace(",", ".")


# ------------------------------------------------------------------ desenho
def rolling_number(x, y, value, size, uid, begin):
    """Número com dígitos que giram como um contador e param no valor real."""
    s = num_pt(value)
    dw = max(width(str(d), "Inter Tight", 900, size) for d in range(10))
    lh = size * 1.12
    out, cx = [], x
    for i, ch in enumerate(s):
        if not ch.isdigit():
            w = width(ch, "Inter Tight", 900, size)
            out.append(f'<text x="{f(cx)}" y="{f(y)}" font-family="{SANS}" font-weight="900" font-size="{size}" fill="{C["text"]}">{ch}</text>')
            cx += w
            continue
        d = int(ch)
        steps = 10 + d
        cid = f"{uid}d{i}"
        col = "".join(
            f'<text x="{f(cx + dw / 2)}" y="{f(y + k * lh)}" text-anchor="middle">{k % 10}</text>' for k in range(steps + 1)
        )
        dur = 1.3 + 0.18 * (len(s) - i)
        out.append(
            f'<clipPath id="{cid}"><rect x="{f(cx - 2)}" y="{f(y - size * 0.8)}" width="{f(dw + 4)}" height="{f(size * 0.9)}"/></clipPath>'
            f'<g clip-path="url(#{cid})"><g font-family="{SANS}" font-weight="900" font-size="{size}" fill="{C["text"]}">'
            f'<animateTransform attributeName="transform" type="translate" from="0 0" to="0 {f(-steps * lh)}" '
            f'dur="{f(dur)}s" begin="{f(begin)}s" fill="freeze" {EASE}/>{col}</g></g>'
        )
        cx += dw
    return "".join(out), cx


def render(d):
    W = 1200
    today = dt.date.fromisoformat(d["today"])
    created = dt.date.fromisoformat(d["created"])
    cur, best = streaks(d["days"], d["today"])
    parts = []

    # cabeçalho da seção
    parts.append(kicker(0, 22, "02", "GitHub em números"))
    upd = today.strftime("%d/%m/%Y")
    label = f"atualizado em {upd}"
    lw = width(label, "Geist Mono", 400, 14)
    parts.append(live_dot(W - lw - 22, 17))
    parts.append(f'<text x="{W}" y="22" text-anchor="end" font-family="{MONO}" font-size="14" fill="{C["dim"]}">{esc(label)}</text>')

    # grade de métricas
    gy, gh, cw = 48, 178, W / 4
    metrics = [
        ("01", "Commits", d["commits_total"], "", f"desde {MESES[created.month - 1]}/{created.year}"),
        ("02", f"Commits em {today.year}", d["commits_year"], "", "no ano atual"),
        ("03", "Sequência atual", cur, "dias" if cur != 1 else "dia", "dias seguidos com contribuição"),
        ("04", "Maior sequência", best, "dias" if best != 1 else "dia", "recorde pessoal"),
    ]
    parts.append(f'<rect x="0.5" y="{gy + 0.5}" width="{W - 1}" height="{gh}" rx="14" fill="{C["bg"]}" stroke="{C["line"]}"/>')
    for i, (idx, lab, val, suf, sub) in enumerate(metrics):
        x0 = i * cw
        if i:
            parts.append(f'<rect x="{f(x0)}" y="{gy + 1}" width="1" height="{gh - 1}" fill="{C["line"]}"/>')
        # linha de destaque que cresce ao carregar
        parts.append(
            f'<rect x="{f(x0 + 28)}" y="{gy + 1}" height="2" width="0" fill="{C["accent"]}">'
            f'<animate attributeName="width" from="0" to="44" dur="0.9s" begin="{f(0.3 + i * 0.15)}s" fill="freeze" {EASE}/></rect>'
        )
        parts.append(
            f'<text x="{f(x0 + 28)}" y="{gy + 40}" font-family="{MONO}" font-weight="500" font-size="13.5" letter-spacing="1.8">'
            f'<tspan fill="{C["accent2"]}">{idx}</tspan><tspan fill="{C["muted"]}" dx="10">{esc(lab.upper())}</tspan></text>'
        )
        num, end = rolling_number(x0 + 26, gy + 120, val, 68, f"m{i}", 0.2 + i * 0.12)
        parts.append(num)
        if suf:
            parts.append(f'<text x="{f(end + 10)}" y="{gy + 120}" font-family="{SANS}" font-weight="600" font-size="22" fill="{C["muted"]}">{suf}</text>')
        parts.append(f'<text x="{f(x0 + 28)}" y="{gy + 152}" font-family="{MONO}" font-size="13" fill="{C["dim"]}">{esc(sub)}</text>')

    # ---- mapa de contribuições (52 semanas)
    py = gy + gh + 22
    ph = 270
    hw = 742
    parts.append(f'<rect x="0.5" y="{py + 0.5}" width="{hw}" height="{ph}" rx="14" fill="{C["bg"]}" stroke="{C["line"]}"/>')
    start = today - dt.timedelta(days=today.weekday() + 1 + 52 * 7) if today.weekday() != 6 else today - dt.timedelta(days=52 * 7)
    cells, total_year = [], 0
    vals = []
    day = start
    while day <= today:
        vals.append(d["days"].get(day.isoformat(), 0))
        day += dt.timedelta(days=1)
    nz = sorted(v for v in vals if v > 0)

    def level(v):
        if v <= 0 or not nz:
            return 0
        q = [nz[int(len(nz) * p)] for p in (0.25, 0.5, 0.75)]
        return 1 + sum(v > t for t in q)

    shades = [C["surface"], "#16244A", "#213C85", "#3561D6", C["accent"]]
    cs, step = 10.4, 12.9
    gx0, gy0 = 26, py + 114
    day, col, last_month = start, 0, None
    months = []
    while day <= today:
        row = (day.weekday() + 1) % 7  # domingo no topo
        v = d["days"].get(day.isoformat(), 0)
        total_year += v
        lv = level(v)
        x = gx0 + col * step
        y = gy0 + row * step
        cells.append(
            f'<rect x="{f(x)}" y="{f(y)}" width="{cs}" height="{cs}" rx="2.5" fill="{shades[lv]}" opacity="0">'
            f'<animate attributeName="opacity" from="0" to="1" dur="0.35s" begin="{f(0.4 + col * 0.022)}s" fill="freeze"/></rect>'
        )
        if row == 0 and day.month != last_month:
            if last_month is not None or day.day <= 7:
                months.append((x, MESES[day.month - 1]))
            last_month = day.month
        if row == 6:
            col += 1
        day += dt.timedelta(days=1)
    gw = (col + 1) * step
    parts.append(f'<text x="26" y="{py + 36}" font-family="{MONO}" font-weight="500" font-size="13.5" letter-spacing="1.8" fill="{C["muted"]}">CONTRIBUIÇÕES · ÚLTIMOS 12 MESES</text>')
    tv, tend = rolling_number(26, py + 76, total_year, 34, "ty", 0.5)
    parts.append(tv)
    parts.append(f'<text x="{f(tend + 8)}" y="{py + 76}" font-family="{SANS}" font-weight="600" font-size="16" fill="{C["muted"]}">contribuições</text>')
    for x, m in months:
        if x < gx0 + gw - 20:
            parts.append(f'<text x="{f(x)}" y="{f(gy0 - 8)}" font-family="{MONO}" font-size="11" fill="{C["dim"]}">{m}</text>')
    parts.append("".join(cells))
    # brilho que varre o mapa
    parts.append(
        f'<defs><linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{C["accent"]}" stop-opacity="0"/>'
        f'<stop offset="0.5" stop-color="{C["accent"]}" stop-opacity="0.22"/><stop offset="1" stop-color="{C["accent"]}" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="hm"><rect x="{gx0}" y="{gy0}" width="{f(gw)}" height="{f(7 * step)}"/></clipPath></defs>'
        f'<g clip-path="url(#hm)"><rect y="{gy0}" width="90" height="{f(7 * step)}" fill="url(#sweep)">'
        f'<animate attributeName="x" values="{gx0 - 100};{f(gx0 + gw + 10)};{f(gx0 + gw + 10)}" keyTimes="0;0.55;1" dur="6s" begin="2s" repeatCount="indefinite"/></rect></g>'
    )
    # legenda
    ly = gy0 + 7 * step + 22
    lx = hw - 26 - 34 - 5 * 15
    parts.append(f'<text x="{f(lx - 8)}" y="{f(ly + 9)}" text-anchor="end" font-family="{MONO}" font-size="11" fill="{C["dim"]}">menos</text>')
    for i, s in enumerate(shades):
        parts.append(f'<rect x="{f(lx + i * 15)}" y="{f(ly)}" width="{cs}" height="{cs}" rx="2.5" fill="{s}"/>')
    parts.append(f'<text x="{f(lx + 5 * 15 + 4)}" y="{f(ly + 9)}" font-family="{MONO}" font-size="11" fill="{C["dim"]}">mais</text>')
    prs = d.get("prs", 0)
    info = f'{num_pt(d.get("repos", 0))} repositórios' + (f" · {num_pt(prs)} pull requests" if prs else "")
    parts.append(f'<text x="26" y="{f(ly + 9)}" font-family="{MONO}" font-size="12" fill="{C["dim"]}">{info}</text>')

    # ---- linguagens
    lx0 = hw + 22
    lw_ = W - lx0
    parts.append(f'<rect x="{f(lx0 + 0.5)}" y="{py + 0.5}" width="{f(lw_ - 1)}" height="{ph}" rx="14" fill="{C["bg"]}" stroke="{C["line"]}"/>')
    parts.append(f'<text x="{f(lx0 + 26)}" y="{py + 36}" font-family="{MONO}" font-weight="500" font-size="13.5" letter-spacing="1.8" fill="{C["muted"]}">LINGUAGENS · VOLUME DE CÓDIGO</text>')
    langs = sorted(((k, v) for k, v in d["languages"].items() if k not in IGNORAR_LINGUAGENS), key=lambda kv: -kv[1])
    total = sum(v for _, v in langs) or 1
    top = langs[:6]
    bw = lw_ - 52
    for i, (name, size) in enumerate(top):
        pct = size / total * 100
        y = py + 74 + i * 32
        parts.append(f'<text x="{f(lx0 + 26)}" y="{f(y)}" font-family="{SANS}" font-weight="500" font-size="16" fill="{C["text"] if i == 0 else C["body"]}">{esc(name)}</text>')
        pct_txt = f"{pct:.1f}".replace(".", ",")
        parts.append(f'<text x="{f(lx0 + 26 + bw)}" y="{f(y)}" text-anchor="end" font-family="{MONO}" font-size="13" fill="{C["muted"]}">{pct_txt}%</text>')
        parts.append(f'<rect x="{f(lx0 + 26)}" y="{f(y + 9)}" width="{f(bw)}" height="3" rx="1.5" fill="{C["line"]}"/>')
        target = max(3, bw * pct / 100)
        parts.append(
            f'<rect x="{f(lx0 + 26)}" y="{f(y + 9)}" width="0" height="3" rx="1.5" fill="{C["accent"] if i == 0 else C["accent2"]}" opacity="{1 if i == 0 else 0.75}">'
            f'<animate attributeName="width" from="0" to="{f(target)}" dur="1.2s" begin="{f(0.6 + i * 0.12)}s" fill="freeze" {EASE}/></rect>'
        )

    H = py + ph + 4
    note = "inclui repositórios privados" if d.get("includes_private") else "somente repositórios públicos"
    parts.append(f'<text x="{W}" y="{H + 22}" text-anchor="end" font-family="{MONO}" font-size="12" fill="{C["dim"]}">dados da API do GitHub · {note}</text>')
    H += 30

    css = font_css(("Inter Tight", 900), ("Inter Tight", 600), ("Inter Tight", 500), ("Geist Mono", 400), ("Geist Mono", 500))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-label="Estatísticas do GitHub de {esc(d["user"])}: {d["commits_total"]} commits, sequência atual de {cur} dias, maior sequência de {best} dias">'
        f"<style>{css}</style>{''.join(parts)}</svg>"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user")
    ap.add_argument("--data")
    ap.add_argument("--save-data")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.data:
        data = json.load(open(a.data))
    else:
        token = os.environ.get("GH_TOKEN")
        if not token or not a.user:
            raise SystemExit("Defina GH_TOKEN e --user.")
        data = fetch(a.user, token)
        if a.save_data:
            json.dump(data, open(a.save_data, "w"))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write(render(data))
    print(f"ok: {a.out} — {data['commits_total']} commits")


if __name__ == "__main__":
    main()
