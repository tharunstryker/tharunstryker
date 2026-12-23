#!/usr/bin/env python3
"""
Self-drift monitor for the tharunstryker profile README.

Idea: psiwatch detects drift between a baseline and a recent window of data.
This script points the same kind of check at my own commit history and
renders the result as SVG panels.

Rules this script follows:
  * Only real data. If an API call fails, it reuses the last good scan
    (scripts/state.json) and marks the panels "stale". It never invents numbers.
  * Standard library only, so the workflow needs no pip install.
  * PSI = sum((recent - baseline) * ln(recent / baseline)) over bins.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

USER = os.getenv("GITHUB_USERNAME", "tharunstryker")
TOKENS = [t for t in (os.getenv("GH_TOKEN_PRIMARY", ""), os.getenv("GITHUB_TOKEN", "")) if t]
FEATURED = "lora-img2img-kit"
IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.getenv("OUT_DIR", os.path.join(ROOT, "dist"))   # published to the `assets` branch, never committed to main
ASSETS = OUT
STATE = os.path.join(OUT, "state.json")

RECENT_DAYS = 90
BASELINE_DAYS = 275          # days 91..365 back
CHART_DAYS = 120
PSI_BINS = 8                 # 3-hour bins for the PSI itself
MIN_BASELINE = 25            # fewer commits than this = "baseline warming up"
MIN_RECENT = 10

# ---------- palette: warm paper + ink, one green accent (Duffy's sweater) ----------
PAPER = "#F7F0DE"            # same cream as the Duffy clips, so there is no visible seam
CARD2, LINE = "#EFE6CF", "#DCCFB3"
INK, MUTED, FAINT = "#2A2420", "#6B6054", "#A79B88"
ACCENT, BLUE, AMBER = "#2F6B4A", "#5B7B99", "#C98A1E"   # recent (Duffy green) / baseline / flagged
OK, WARN, BAD = "#5C8A5E", "#C98A1E", "#A8372A"
NIGHT, DAY = "#8797AB", "#E3D8BF"
BG, SURF, TEXT = PAPER, CARD2, INK
RECENT, BASE = ACCENT, BLUE
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"
SERIF = "'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, 'DejaVu Serif', serif"
CLIPS = os.path.join(ROOT, "assets", "clips")


# ======================================================================
# data fetching
# ======================================================================
def _request(url, data=None, token=None, accept=None):
    h = {"User-Agent": f"{USER}-profile-monitor"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if accept:
        h["Accept"] = accept
    if data is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def gh(url, data=None):
    """Call GitHub with each available token in turn; None if all fail."""
    for tok in TOKENS or [None]:
        try:
            return _request(url, data=data, token=tok, accept="application/vnd.github+json")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and TOKENS and tok != TOKENS[-1]:
                continue
            print(f"[warn] {url.split('/repos/')[0]} -> HTTP {e.code}", file=sys.stderr)
        except Exception as e:  # network, timeout, bad json
            print(f"[warn] {url.split('/repos/')[0]} -> {e}", file=sys.stderr)
    return None


def public_json(url):
    try:
        return _request(url)
    except Exception as e:
        print(f"[warn] {url.split('/repos/')[0]} -> {e}", file=sys.stderr)
        return None


def fetch_commit_times(now):
    """Commits (short sha, IST time) from the search API, newest first, max 1000. None if the first page fails."""
    since = now - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    out, capped, incomplete, partial, total = [], False, False, False, None
    for page in range(1, 11):
        d = gh(f"https://api.github.com/search/commits?q=author:{USER}+author-date:%3E{since:%Y-%m-%d}"
               f"&sort=author-date&order=desc&per_page=100&page={page}")
        if not d or "items" not in d:
            if page == 1:
                return None
            partial = True                                   # a later page failed: we only have part of the list
            break
        if page == 1:
            total = d.get("total_count")
        if d.get("incomplete_results"):
            incomplete = True                                # GitHub itself says the search skipped some results
        if not d["items"]:
            break                                            # an EMPTY page is the real end of the list
        for it in d["items"]:
            raw = it["commit"]["author"]["date"]
            try:
                t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                continue
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            out.append(((it.get("sha") or "")[:12], t.astimezone(IST).isoformat(),
                        (it.get("repository") or {}).get("full_name") or ""))
        # NOTE: a short page does NOT mean the end. GitHub search sometimes returns fewer than 100 items
        # mid-list, which used to cut the scan off early (the "lost commits" bug). Keep going until the
        # list is empty or we have the number GitHub says exists.
        if total is not None and len(out) >= min(total, 1000):
            capped = total > 1000                            # more exist than the search API will ever show
            break
        if page == 10:
            capped = True
    return {"items": out, "capped": capped, "incomplete": incomplete, "partial": partial, "total": total}


def fetch_daily(now):
    """Daily contribution counts for the last CHART_DAYS days (GraphQL calendar)."""
    q = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){contributionsCollection(from:$f,to:$t){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    frm = now - timedelta(days=CHART_DAYS + 7)
    d = gh("https://api.github.com/graphql", {"query": q, "variables": {
        "u": USER, "f": frm.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "t": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}})
    try:
        weeks = d["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        days = {x["date"]: x["contributionCount"] for w in weeks for x in w["contributionDays"]}
    except (TypeError, KeyError):
        return None
    start = (now - timedelta(days=CHART_DAYS - 1)).date()
    return [(start + timedelta(days=i)).isoformat() for i in range(CHART_DAYS)], \
           [days.get((start + timedelta(days=i)).isoformat(), 0) for i in range(CHART_DAYS)]


def fetch_projects():
    info = {"psiwatch": {}}
    p = public_json("https://pypi.org/pypi/psiwatch/json")
    if p:
        i = p.get("info", {})
        ver = i.get("version")
        files = p.get("releases", {}).get(ver, []) or p.get("urls", [])
        up = files[0].get("upload_time_iso_8601", "")[:10] if files else ""
        info["psiwatch"].update(version=ver, released=up, zero_deps=not (i.get("requires_dist") or []),
                                python=i.get("requires_python") or "")
    s = public_json("https://pypistats.org/api/packages/psiwatch/recent")
    if s and s.get("data"):
        info["psiwatch"]["last_month"] = s["data"].get("last_month")
    r = gh(f"https://api.github.com/repos/{USER}/psiwatch")
    if r:
        info["psiwatch"]["stars"] = r.get("stargazers_count")
    return info


def alias(name):
    """Replace 'owner/repo' with a keyed hash. Names already hashed are returned unchanged."""
    if "/" not in name:
        return name
    import hashlib, hmac
    key = (os.getenv("GH_TOKEN_PRIMARY") or "public").encode()
    return hmac.new(key, name.encode(), hashlib.sha256).hexdigest()[:16]


PUBLIC = []   # filled by fetch_repo_languages: public, non-fork repos only


def fetch_repo_languages():
    """{repo full name: {language: bytes}} for my own, non-fork repos. None if the repo list can't be read."""
    repos = []
    for base in (f"https://api.github.com/user/repos?affiliation=owner&per_page=100",     # includes private with a user token
                 f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100"):   # public only
        repos = []
        for page in range(1, 6):
            d = gh(f"{base}&page={page}")
            if not isinstance(d, list):
                break
            repos += d
            if len(d) < 100:
                break
        repos = [r for r in repos if (r.get("owner") or {}).get("login", "").lower() == USER.lower()]
        if repos:
            break
    if not repos:
        return None
    out = {}
    PUBLIC.clear()
    for r in repos:
        if (not r.get("private") and not r.get("fork") and not r.get("archived")
                and r.get("name", "").lower() not in (USER.lower(), USER.lower() + "-old")):
            PUBLIC.append({"name": r["name"], "lang": r.get("language") or "", "desc": r.get("description") or "",
                           "pushed": r.get("pushed_at") or ""})   # public repos only: this goes on the page
    for r in repos:
        if r.get("fork") or r.get("name", "").lower() in (USER.lower(), USER.lower() + "-old"):   # forks are not mine; the profile repo is just this page
            continue
        langs = gh(r["languages_url"])
        if isinstance(langs, dict) and langs:
            out[r["full_name"]] = langs
    return out


# ======================================================================
# analysis
# ======================================================================
DAY_CAP = 4                  # one huge day (an upload, a rebase) must not decide the verdict


def day_weights(times):
    """Each commit on a busy day counts less, so a day never contributes more than DAY_CAP commits."""
    per = {}
    for t in times:
        d = datetime.fromisoformat(t).date()
        per[d] = per.get(d, 0) + 1
    return {d: min(1.0, DAY_CAP / n) for d, n in per.items()}


def hour_hist(times, weights=None):
    h = [0.0] * 24
    for t in times:
        dt = datetime.fromisoformat(t)
        h[dt.hour] += weights[dt.date()] if weights else 1
    return h


def psi(base, recent, eps=1e-4):
    tb, tr = sum(base), sum(recent)
    if not tb or not tr:
        return None, []
    parts = []
    for b, r in zip(base, recent):
        pb, pr = max(b / tb, eps), max(r / tr, eps)
        parts.append((pr - pb) * math.log(pr / pb))
    return sum(parts), parts


def status_for(v):
    if v is None:
        return "WARMING UP", MUTED
    if v < 0.10:
        return "STABLE", OK
    if v < 0.25:
        return "DRIFTING", WARN
    return "REGIME CHANGE", BAD


def analyse(times, now):
    cut_recent = now - timedelta(days=RECENT_DAYS)
    cut_base = now - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    rec = [t for t in times if datetime.fromisoformat(t) >= cut_recent]
    base = [t for t in times if cut_base <= datetime.fromisoformat(t) < cut_recent]
    wts = day_weights(times)
    hr, hb = hour_hist(rec, wts), hour_hist(base, wts)
    k = 24 // PSI_BINS
    br = [sum(hr[i:i + k]) for i in range(0, 24, k)]
    bb = [sum(hb[i:i + k]) for i in range(0, 24, k)]
    enough = len(rec) >= MIN_RECENT and len(base) >= MIN_BASELINE
    val, parts = psi(bb, br) if enough else (None, [])
    top = None
    if parts:
        i = max(range(len(parts)), key=lambda j: parts[j])
        top = f"{i * k:02d}:00-{i * k + k - 1:02d}:59"

    def night(h):
        n = sum(h)
        return round(100 * sum(h[x] for x in list(range(0, 6)) + [22, 23]) / n) if n else None

    def peak(h):
        return max(range(24), key=lambda x: h[x]) if sum(h) else None

    return {"psi": val, "n_recent": len(rec), "n_base": len(base), "hist_recent": hr, "hist_base": hb,
            "top_bin": top, "night_recent": night(hr), "night_base": night(hb),
            "peak_recent": peak(hr), "peak_base": peak(hb)}


LANG_EPS = 0.005          # smoothing for the language PSI (a language with 0 recent commits must not explode it)
LANG_EXCLUDE = {"HTML", "CSS", "SCSS", "Sass", "Less", "Jupyter Notebook"}   # often generated: they would drown real code


def human_bytes(n):
    if n >= 1_000_000:
        return f"{n / 1e6:.1f} MB"
    if n >= 1000:
        return f"{n / 1000:.0f} KB"
    return f"{int(n)} B"


def analyse_languages(repo_langs, commit_repos, mem, now):
    """Rows of (language, share of all code, share of last 90d commits, share of the 275d before, code bytes).
    PSI compares the commit mix before vs recent, like the drift clock. Code size is shown for reference."""
    if not repo_langs:
        return None
    repos = {r: {l: b for l, b in ls.items() if l not in LANG_EXCLUDE} for r, ls in repo_langs.items()}
    repos = {r: ls for r, ls in repos.items() if ls}
    if not repos:
        return None
    code = {}
    for ls in repos.values():
        for l, b in ls.items():
            code[l] = code.get(l, 0) + b
    cut_r = now - timedelta(days=RECENT_DAYS)
    cut_b = now - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    wts = day_weights(list(mem.values()))
    recent, before = {}, {}
    n_recent = m_recent = m_before = 0
    for sha, iso in mem.items():
        dt = datetime.fromisoformat(iso)
        if dt < cut_b:
            continue
        is_recent = dt >= cut_r
        n_recent += is_recent
        ls = repos.get(commit_repos.get(sha, ""))
        if not ls:
            continue
        bucket = recent if is_recent else before
        if is_recent:
            m_recent += 1
        else:
            m_before += 1
        w, tb = wts[dt.date()], sum(ls.values())
        for l, b in ls.items():
            bucket[l] = bucket.get(l, 0) + w * b / tb
    norm = lambda d: ({l: v / sum(d.values()) for l, v in d.items()} if sum(d.values()) else {})
    cs, rs, bs = norm(code), norm(recent), norm(before)
    names = sorted(set(cs) | set(rs) | set(bs), key=lambda l: -max(cs.get(l, 0), rs.get(l, 0), bs.get(l, 0)))
    keep = [l for l in names if max(cs.get(l, 0), rs.get(l, 0), bs.get(l, 0)) >= 0.03][:7]
    rows = [(l, cs.get(l, 0.0), rs.get(l, 0.0), bs.get(l, 0.0), code.get(l, 0)) for l in keep]
    rest = [l for l in names if l not in keep]
    o = (sum(cs.get(l, 0) for l in rest), sum(rs.get(l, 0) for l in rest), sum(bs.get(l, 0) for l in rest),
         sum(code.get(l, 0) for l in rest))
    if max(o[:3]) >= 0.005:                                   # an "Other" row of 0% / 0% says nothing
        rows.append(("Other",) + o)
    val, top = None, None
    if recent and before and m_recent >= MIN_RECENT // 2 and m_before >= MIN_BASELINE // 2:
        val, parts = psi([r[3] for r in rows], [r[2] for r in rows], eps=LANG_EPS)
        if parts:
            top = rows[max(range(len(parts)), key=lambda j: parts[j])][0]
    return {"rows": rows, "psi": val, "top": top, "repos": len(repos), "total_bytes": sum(code.values()),
            "recent_commits": n_recent, "matched": m_recent}


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def analyse_heat(mem, now):
    """7 weekdays x 8 three-hour blocks. Cell = (share of recent commits) - (share of commits in the 275d before)."""
    cut_r = now - timedelta(days=RECENT_DAYS)
    cut_b = now - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    wts = day_weights(list(mem.values()))
    rec = [[0.0] * 8 for _ in range(7)]
    bef = [[0.0] * 8 for _ in range(7)]
    nr = nb = 0
    for iso in mem.values():
        dt = datetime.fromisoformat(iso)
        if dt < cut_b:
            continue
        w = wts[dt.date()]
        if dt >= cut_r:
            rec[dt.weekday()][dt.hour // 3] += w
            nr += 1
        else:
            bef[dt.weekday()][dt.hour // 3] += w
            nb += 1
    tr, tb = sum(map(sum, rec)), sum(map(sum, bef))
    if nr < MIN_RECENT or nb < MIN_BASELINE or not tr or not tb:
        return None
    diff = [[rec[d][h] / tr - bef[d][h] / tb for h in range(8)] for d in range(7)]
    cells = [(diff[d][h], d, h) for d in range(7) for h in range(8)]
    busiest = max(((rec[d][h] / tr, d, h) for d in range(7) for h in range(8)))
    return {"diff": diff, "shift": 0.5 * sum(abs(c[0]) for c in cells),     # share of commits that moved slot
            "gain": max(cells), "drop": min(cells), "busiest": busiest, "n_recent": nr, "n_before": nb}


# ======================================================================
# dancers: small looping GIFs that rotate daily through the panels
# ======================================================================
try:
    from PIL import Image, ImageChops, ImageDraw, ImageSequence, ImageStat
except ImportError:          # dancers are optional; the panels still render without Pillow
    Image = None

DANCERS = os.getenv("DANCERS_DIR", os.path.join(ROOT, "assets", "dancers"))
FRAME_MS = 80            # no dancer frame is held longer than this: 80 ms is 12.5 fps (the clips were exported at 10 fps)
_dancer_cache = {}


def _rgb(hexcol):
    h = hexcol.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def list_dancers():
    if not os.path.isdir(DANCERS):
        return []
    return sorted(os.path.join(DANCERS, f) for f in os.listdir(DANCERS) if f.lower().endswith((".gif", ".webp")))


def _best_loop(thumbs, lo=18, hi=34):
    """Window of frames whose last frame looks most like its first (cheap seam search)."""
    n = len(thumbs)
    if n <= hi:
        return 0, n
    diff = lambda a, b: ImageStat.Stat(ImageChops.difference(a, b)).mean[0]
    best = None
    for L in range(lo, hi + 1):
        for i in range(0, n - L + 1):
            j = i + L - 1
            d = diff(thumbs[j], thumbs[i])
            if j + 1 < n:
                d = (d + diff(thumbs[j + 1], thumbs[i])) / 2
            score = d - 0.05 * L
            if best is None or score < best[0]:
                best = (score, i, L)
    return best[1], best[2]


def _is_bust(frames):
    """True when the figure is cut off by the bottom of the frame (waist-up or zoomed-out shots).
    A full-body figure touches the bottom with two feet (under 0.12 of its height wide); a cut torso or skirt
    is far wider (0.40 or more), so 0.25 separates them cleanly."""
    bw, bh = frames[0].size
    vals = []
    for f in frames[:: max(1, len(frames) // 5)]:
        row = f.getchannel("A").crop((0, bh - 3, bw, bh - 1)).point(lambda v: 255 if v > 24 else 0)
        vals.append(ImageStat.Stat(row).mean[0] / 255 * bw / bh)
    return sorted(vals)[len(vals) // 2] > 0.25


def _render_dancer(path, S):
    """Crop to the character, fit it on a cream stage disc, flatten onto the paper colour, shrink."""
    import base64, io
    paper = _rgb(PAPER)
    src = Image.open(path)
    frames, durs = [], []
    for fr in ImageSequence.Iterator(src):
        frames.append(fr.convert("RGBA"))
        durs.append(int(fr.info.get("duration") or 0))
    durs = [min(max(d if d else 100, 60), 200, FRAME_MS) for d in durs]
    white = lambda im: Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im)
    thumbs = [white(f).convert("L").resize((48, 48)) for f in frames]
    i0, L = _best_loop(thumbs)
    frames, durs = frames[i0:i0 + L], durs[i0:i0 + L]
    box = None
    for f in frames:                                  # union box of the visible pixels
        b = f.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box:
        frames = [f.crop(box) for f in frames]
    bw, bh = frames[0].size
    bust = _is_bust(frames)
    k = S * 0.95 / max(bw, bh)
    nw, nh = max(1, round(bw * k)), max(1, round(bh * k))
    SS = 4
    big = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
    m = int(S * 0.02 * SS)
    ImageDraw.Draw(big).ellipse((m, m, S * SS - m, S * SS - m), fill=_rgb(CARD2) + (255,),
                                outline=_rgb(LINE) + (255,), width=int(1.6 * SS))
    stage = big.resize((S, S), Image.LANCZOS)
    mk = Image.new("L", (S * SS, S * SS), 0)                       # clip every dancer to the disc
    ImageDraw.Draw(mk).ellipse((m, m, S * SS - m, S * SS - m), fill=255)
    mask = mk.resize((S, S), Image.LANCZOS)
    out = []
    for f in frames:
        base = Image.new("RGBA", (S, S), paper + (255,))
        base.alpha_composite(stage)
        ch = f.convert("RGBa").resize((nw, nh), Image.LANCZOS).convert("RGBA")   # premultiplied: no halo
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        layer.alpha_composite(ch, ((S - nw) // 2, S - nh - int(S * 0.01) if bust else (S - nh) // 2))   # a bust sits on the disc's bottom edge, which crops its flat cut
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        base.alpha_composite(layer)
        out.append(base.convert("RGB"))
    while True:
        mont = Image.new("RGB", (S * 4, S * 2), paper)
        for j in range(8):
            mont.paste(out[min(len(out) - 1, j * len(out) // 8)], ((j % 4) * S, (j // 4) * S))
        pal = mont.quantize(colors=48, method=Image.MEDIANCUT, dither=Image.NONE)
        p = pal.getpalette()
        near = min(range(len(p) // 3), key=lambda e: sum(abs(p[3 * e + c] - paper[c]) for c in range(3)))
        p[3 * near:3 * near + 3] = list(paper)         # background colour exactly, so no visible box
        pal.putpalette(p)
        q = [f.quantize(palette=pal, dither=Image.NONE) for f in out]
        bg = q[0].getpixel((0, 0))                      # whichever index the corner landed on becomes paper exactly
        pp = pal.getpalette()
        pp[3 * bg:3 * bg + 3] = list(paper)
        for f in q:
            f.putpalette(pp)
        buf = io.BytesIO()
        q[0].save(buf, format="GIF", save_all=True, append_images=q[1:], duration=durs, loop=0,
                  optimize=True, disposal=1)
        data = buf.getvalue()
        if len(data) <= 380_000 or len(out) <= 10:
            return base64.b64encode(data).decode()
        out = out[::2]                                  # too heavy: drop every other frame, keep speed
        durs = [durs[x] + durs[x + 1] if x + 1 < len(durs) else durs[x] for x in range(0, len(durs), 2)]


def mixed(files, now):
    """Shuffled dancers; each scan jumps 5 ahead, so new ones show up and all get a turn."""
    import random
    n = run_index(now)
    order = random.Random(n // len(files)).sample(files, len(files))   # reshuffled every len(files) scans
    start = (n * 5) % len(files)
    return order[start:] + order[:start]


def dancer_for(slot, now, size):
    """Base64 GIF for a slot. Slots get different dancers, rotating by date."""
    files = list_dancers()
    if not files or Image is None:
        return None
    path = mixed(files, now)[slot % len(files)]
    key = (path, size)
    if key not in _dancer_cache:
        try:
            _dancer_cache[key] = _render_dancer(path, size)
        except Exception as e:
            print(f"[warn] dancer {os.path.basename(path)} failed: {e}", file=sys.stderr)
            _dancer_cache[key] = None
    return _dancer_cache[key]


def dancer_names(now):
    files = list_dancers()
    return [os.path.basename(f) for f in mixed(files, now)[:5]]


def dancer_tag(b64, x, y, size):
    if not b64:
        return ""
    return f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:image/gif;base64,{b64}"/>'


# ======================================================================
# svg helpers
# ======================================================================
def svg_open(w, h, title, extra_css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>'
            f'<style>text{{font-family:{MONO}}} .s{{font-family:{SERIF}}}{extra_css}</style>')


def panel(w, h, fill=True):
    f = BG if fill else "none"
    return (f'<rect x="1.5" y="1.5" width="{w-3}" height="{h-3}" rx="22" fill="{f}" stroke="{LINE}" stroke-width="3"/>')


def txt(x, y, s, size=18, fill=INK, anchor="start", weight=400, cls="", extra=""):
    c = f' class="{cls}"' if cls else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}"{c} {extra}>{escape(str(s))}</text>')


def fmt_date(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y").lstrip("0")
    except Exception:
        return ""


def hh(x):
    return "--" if x is None else f"{x:02d}:00"


def stage_for(v):
    """green / yellow / red, matching the PSI gauge zones (no data counts as green)."""
    if v is None or v < 0.10:
        return "green"
    return "yellow" if v < 0.25 else "red"


def run_index(now):
    """Counts scans: +1 for every scheduled run (07:00 and 19:00 IST), so every scan shows new clips."""
    return now.toordinal() * 2 + (1 if now.hour >= 12 else 0)


def pick_clip(v, now):
    """Two clips per stage; the pair alternates on every scan."""
    return f"{stage_for(v)}-{'a' if run_index(now) % 2 == 0 else 'b'}"


def clip_b64(clip):
    import base64
    p = os.path.join(CLIPS, f"{clip}.gif")
    return base64.b64encode(open(p, "rb").read()).decode() if os.path.exists(p) else None


# ======================================================================
# panels
# ======================================================================
def gauge(x, y, w, v):
    """Horizontal PSI gauge 0..0.40 with the three standard zones."""
    top = 0.40
    z1, z2 = w * 0.10 / top, w * 0.25 / top
    s = (f'<rect x="{x}" y="{y}" width="{z1}" height="14" rx="7" fill="{OK}"/>'
         f'<rect x="{x+z1+3}" y="{y}" width="{z2-z1-6}" height="14" fill="{WARN}"/>'
         f'<rect x="{x+z2}" y="{y}" width="{w-z2}" height="14" rx="7" fill="{BAD}"/>')
    s += txt(x, y + 40, "0", 17, MUTED) + txt(x + z1, y + 40, "0.10", 17, MUTED, "middle")
    s += txt(x + z2, y + 40, "0.25", 17, MUTED, "middle") + txt(x + w, y + 40, "0.40+", 17, MUTED, "end")
    if v is not None:
        mx = x + min(v, top) / top * w
        s += (f'<path d="M{mx} {y-4} l-9 -12 h18 z" fill="{INK}"/>'
              f'<rect x="{mx-2}" y="{y-4}" width="4" height="22" fill="{INK}"/>')
    return s


def header_svg(d, daily, stale, now, clip=None):
    w, h = 900, 330
    v = d["psi"]
    label, colour = status_for(v)
    s = svg_open(w, h, f"{USER}: self-drift monitor. Status {label}. Duffy reacts to it.",
                 "@keyframes pl{0%,100%{opacity:1}50%{opacity:.3}}.pl{animation:pl 2.4s ease-in-out infinite}")
    s += f'<defs><clipPath id="clip"><rect x="1.5" y="1.5" width="{w-3}" height="{h-3}" rx="22"/></clipPath></defs>'
    s += panel(w, h)
    b64 = clip_b64(clip) if clip else None
    if b64:
        s += (f'<g clip-path="url(#clip)"><image x="0" y="0" width="588" height="{h}" preserveAspectRatio="xMidYMid slice" '
              f'href="data:image/gif;base64,{b64}"/></g>')
    X = 612
    R = w - 28
    s += f'<circle class="pl" cx="{X+7}" cy="46" r="7" fill="{colour}"/>'
    s += txt(X + 22, 52, label, 19, colour, weight=700)
    first = d["n_recent"] == 0 and d["n_base"] == 0 and not daily
    s += txt(X, 76, "awaiting first scan" if first else f"scan {now:%d %b, %H:%M} IST" + (" (stale)" if stale else ""), 14, FAINT)
    s += txt(X, 124, USER, 33, INK, weight=700, cls="s")
    s += txt(X, 158, "I build drift detectors", 20, INK, cls="s")
    s += txt(X, 183, "for machine learning.", 20, INK, cls="s")
    s += txt(X, 216, "This page runs one on me.", 19, ACCENT, cls="s", extra='font-style="italic"')
    s += txt(X, 254, "PSI " + ("--" if v is None else f"{v:.2f}"), 38, INK, weight=700)
    s += gauge(X, 282, R - X, v)
    s += panel(w, h, fill=False)
    return s + "</svg>"


def clock_svg(d, stale):
    w, h = 1000, 620
    hb, hr = d["hist_base"], d["hist_recent"]
    nb, nr = max(sum(hb), 1), max(sum(hr), 1)
    sb, sr = [x / nb for x in hb], [x / nr for x in hr]
    m = max(sb + sr + [0.001])
    cx, cy, r0, r1 = 290, 335, 44, 168

    def rad(p):
        return r0 + (r1 - r0) * math.sqrt(p / m)

    def wedge(i, r_in, r_out, pad=0.012):
        a0 = (i / 24 + pad) * 2 * math.pi - math.pi / 2
        a1 = ((i + 1) / 24 - pad) * 2 * math.pi - math.pi / 2
        p = lambda r, a: (cx + r * math.cos(a), cy + r * math.sin(a))
        x0, y0 = p(r_out, a0); x1, y1 = p(r_out, a1); x2, y2 = p(r_in, a1); x3, y3 = p(r_in, a0)
        return f"M{x0:.1f} {y0:.1f} A{r_out:.1f} {r_out:.1f} 0 0 1 {x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f} A{r_in:.1f} {r_in:.1f} 0 0 0 {x3:.1f} {y3:.1f}Z"

    s = svg_open(w, h, "Commit hour distribution: baseline versus recent, as a radial chart.")
    s += panel(w, h)
    s += txt(40, 58, "DRIFT CLOCK", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(40, 90, "when I commit: then vs now (IST)", 19, MUTED)
    for i in range(24):
        night = i < 6 or i >= 22
        s += f'<path d="{wedge(i, r1+12, r1+20, 0.004)}" fill="{NIGHT if night else DAY}"/>'
    for f in (0.25, 0.5, 0.75, 1.0):
        s += f'<circle cx="{cx}" cy="{cy}" r="{rad(m*f):.1f}" fill="none" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="3 6"/>'
    for i in range(24):
        if sr[i] > 0:
            s += f'<path d="{wedge(i, r0, rad(sr[i]), 0.03)}" fill="{ACCENT}" opacity=".85"/>'
    for i in range(24):
        if sb[i] > 0:
            s += f'<path d="{wedge(i, r0, rad(sb[i]))}" fill="none" stroke="{BLUE}" stroke-width="2.6"/>'
    s += f'<circle cx="{cx}" cy="{cy}" r="{r0-4}" fill="{SURF}" stroke="{LINE}" stroke-width="2"/>'
    s += txt(cx, cy + 6, "IST", 19, INK, "middle", 700)
    for hr_, lab in ((0, "00"), (6, "06"), (12, "12"), (18, "18")):
        a = hr_ / 24 * 2 * math.pi - math.pi / 2 + math.pi / 24
        s += txt(cx + (r1 + 44) * math.cos(a), cy + (r1 + 44) * math.sin(a) + 7, lab, 22, MUTED, "middle")
    x = 580
    label, colour = status_for(d["psi"])
    s += txt(x, 146, "PSI", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(x, 224, "--" if d["psi"] is None else f"{d['psi']:.3f}", 84, INK, weight=700)
    s += f'<circle cx="{x+9}" cy="262" r="8" fill="{colour}"/>' + txt(x + 28, 270, label, 23, colour, weight=700)
    rows = [("top driver", d["top_bin"] or "--"),
            ("peak hour", f"{hh(d['peak_base'])} > {hh(d['peak_recent'])}"),
            ("night share", "--" if d["night_recent"] is None or d["night_base"] is None
             else f"{d['night_base']}% > {d['night_recent']}%"),
            ("commits", f"{d['n_base']} / {d['n_recent']}")]
    y = 340
    for k, v in rows:
        s += txt(x, y, k, 20, MUTED) + txt(x + 380, y, v, 22, INK, "end", 700)
        s += f'<line x1="{x}" y1="{y+16}" x2="{x+380}" y2="{y+16}" stroke="{LINE}" stroke-width="2"/>'
        y += 50
    s += f'<rect x="{x}" y="{y+8}" width="26" height="14" rx="3" fill="none" stroke="{BLUE}" stroke-width="2.6"/>'
    s += txt(x + 36, y + 21, f"before ({BASELINE_DAYS}d)", 18, MUTED)
    s += f'<rect x="{x+210}" y="{y+8}" width="26" height="14" rx="3" fill="{ACCENT}"/>'
    s += txt(x + 246, y + 21, f"recent ({RECENT_DAYS}d)", 18, MUTED)
    foot = "GitHub commits (max 4 a day), psi over 3-hour bins, night = 22:00-05:59"
    if d.get("capped"):
        foot += ", capped at 1000"
    if stale:
        foot += ", stale scan"
    s += txt(40, h - 26, foot, 16, FAINT)
    return s + "</svg>"


def control_svg(daily, stale, dancer_fn=None):
    w, h = 1000, 460
    s = svg_open(w, h, "Daily contributions as a statistical control chart with mean and upper control limit.")
    s += panel(w, h)
    s += txt(40, 58, "CONTROL CHART", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(40, 90, f"contributions per day, last {CHART_DAYS} days", 19, MUTED)
    if not daily:
        s += txt(w / 2, h / 2 + 10, "waiting for first scan", 24, MUTED, "middle")
        return s + "</svg>"
    dates, vals = daily
    n = len(vals)
    mu = sum(vals) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / n)
    ucl = mu + 3 * sd
    top = max(max(vals), ucl, 1) * 1.1
    L, R, T, B = 74, w - 160, 130, h - 70          # the right margin holds the mean / limit labels
    X = lambda i: L + (i + 0.5) * (R - L) / n
    Y = lambda v: B - v / top * (B - T)
    i = 0
    while i < n:
        if vals[i] == 0:
            j = i
            while j < n and vals[j] == 0:
                j += 1
            if j - i >= 7:
                s += f'<rect x="{X(i)-3:.1f}" y="{T}" width="{X(j-1)-X(i)+6:.1f}" height="{B-T}" fill="{CARD2}" rx="4"/>'
            i = j
        else:
            i += 1
    raw = top / 1.1 / 4
    step = next(x * 10 ** e for e in range(0, 5) for x in (1, 2, 5) if x * 10 ** e >= raw)
    gv = 0
    while gv <= top / 1.1 + 1e-9:
        s += f'<line x1="{L}" y1="{Y(gv):.1f}" x2="{R}" y2="{Y(gv):.1f}" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="2 6"/>'
        s += txt(L - 10, Y(gv) + 6, f"{gv:.0f}", 16, FAINT, "end")
        gv += step
    if dancer_fn:
        # Biggest empty area: the header band right of the title is free, and so is the plot above the
        # limit line. Try the largest dancer first, shrink until it fits clear of every flagged column.
        TEXT_R = 470                                     # title and subtitle end before this x
        cap = (Y(ucl) if ucl < top else Y(max(vals))) - 36
        spikes = [X(k) for k, v in enumerate(vals) if v > ucl]
        pick = None
        for D in range(200, 95, -8):
            best = None
            cx = L + D / 2 + 8
            while cx <= R - D / 2 - 8:
                y_top = 14 if cx - D / 2 >= TEXT_R else 104
                if cap - y_top >= D:
                    dist = min([abs(cx - sx) for sx in spikes] or [999])
                    if dist > D / 2 + 16:
                        score = min(dist, 200) - 0.2 * abs(cx - (L + R) / 2)
                        if best is None or score > best[0]:
                            best = (score, cx, y_top)
                cx += 8
            if best:
                pick = (D, best)
                break
        if pick:
            D, (_, cx, y_top) = pick
            s += dancer_tag(dancer_fn(D), round(cx - D / 2), round(y_top + (cap - y_top - D) / 2), D)
        else:                                            # no room anywhere: small one in the header corner
            s += dancer_tag(dancer_fn(92), w - 40 - 92, 14, 92)
    bw = max((R - L) / n - 2, 1.5)
    flagged = []
    for k, v in enumerate(vals):
        if v <= 0:
            continue
        out = v > ucl
        s += (f'<rect x="{X(k)-bw/2:.1f}" y="{Y(v):.1f}" width="{bw:.1f}" height="{B-Y(v):.1f}" rx="1.5" '
              f'fill="{AMBER if out else ACCENT}" opacity="{1 if out else .8}"/>')
        if out:
            flagged.append((k, v))
    s += f'<line x1="{L}" y1="{Y(mu):.1f}" x2="{R+8}" y2="{Y(mu):.1f}" stroke="{INK}" stroke-width="2" stroke-dasharray="8 6"/>'
    ym, yl = Y(mu) + 6, (Y(ucl) + 6 if ucl < top else None)
    if yl is not None and abs(yl - ym) < 22:                 # lines close together: keep the two labels apart
        ym, yl = ym + 11, yl - 11
    s += txt(R + 14, ym, f"mean {mu:.1f}", 17, INK, "start", 700)
    if ucl < top:
        s += f'<line x1="{L}" y1="{Y(ucl):.1f}" x2="{R+8}" y2="{Y(ucl):.1f}" stroke="{AMBER}" stroke-width="2" stroke-dasharray="2 6"/>'
        s += txt(R + 14, yl, f"limit {ucl:.1f}", 17, AMBER, "start", 700)
    taken = []                                               # value labels never sit on top of each other
    for k, v in sorted(flagged, key=lambda f: -f[1])[:8]:
        cx, cy = X(k), Y(v) - 11
        s += f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{AMBER}"/>'
        for dy in (0, 20, 40):
            by = Y(v) - 26 - dy
            box = (cx - 14, by - 14, cx + 14, by + 5)
            if not any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
                taken.append(box)
                s += txt(cx, by, v, 16, AMBER, "middle", 700)
                break
    last_m = None
    for k, ds in enumerate(dates):
        dt = datetime.fromisoformat(ds)
        if dt.month != last_m and (k == 0 or dt.day <= 7):
            s += txt(X(k), B + 30, dt.strftime("%b"), 18, MUTED, "start" if k == 0 else "middle")
            last_m = dt.month
    s += txt(40, h - 20, f"limit = mean + 3 sigma. Outside it: {len(flagged)} day(s). Shaded = gap of 7+ days" + (", stale scan" if stale else ""), 16, FAINT)
    return s + "</svg>"


def short_lang(name):
    m = {"Jupyter Notebook": "Notebook", "Dockerfile": "Docker", "Objective-C": "Obj-C", "Vim Script": "Vim"}
    n = m.get(name, name)
    return n if len(n) <= 12 else n[:11] + "…"


def lang_svg(L, stale, dancer=None):
    w = 1000
    rows = L["rows"] if L else []
    RH = 54
    h = max(560, 150 + len(rows) * RH + 80)
    s = svg_open(w, h, "Languages: all my code versus the last 90 days of commits, with the 275 days before as a tick.")
    s += panel(w, h)
    s += txt(40, 58, "LANGUAGE DRIFT", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(40, 90, "what I've built vs what I'm writing now", 19, MUTED)
    if not L:
        s += txt(w / 2, h / 2 + 10, "waiting for first scan", 24, MUTED, "middle")
        return s + "</svg>"
    s += dancer_tag(dancer, w - 40 - 120, 14, 120)
    mx = max([max(r[1], r[2], r[3]) for r in rows] + [0.01])
    X0, BW = 200, 270
    y = 136
    for name, c, r, b, size in rows:
        s += txt(40, y + 28, short_lang(name), 21, INK, weight=700)
        s += f'<rect x="{X0}" y="{y+6}" width="{max(r/mx*BW, 2):.1f}" height="16" rx="3" fill="{ACCENT}"/>'
        tx = X0 + b / mx * BW                                   # tick: where this language stood in the 275 days before
        s += f'<rect x="{tx-1.5:.1f}" y="{y+1}" width="3" height="26" fill="{INK}"/>'
        s += f'<rect x="{X0}" y="{y+31}" width="{max(c/mx*BW, 2):.1f}" height="12" rx="3" fill="none" stroke="{BLUE}" stroke-width="2.4"/>'
        s += txt(X0 + BW + 16, y + 21, f"{r*100:.0f}%", 19, ACCENT, weight=700)
        s += txt(X0 + BW + 16, y + 43, f"{c*100:.0f}% · {human_bytes(size)}", 16, BLUE)
        y += RH
    x = 690
    label, colour = status_for(L["psi"])
    s += txt(x, 196, "PSI", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(x, 270, "--" if L["psi"] is None else f"{L['psi']:.3f}", 72, INK, weight=700)
    s += f'<circle cx="{x+9}" cy="304" r="8" fill="{colour}"/>' + txt(x + 28, 312, label, 23, colour, weight=700)
    facts = [("top driver", short_lang(L["top"]) if L["top"] else "--"),
             ("all my code", human_bytes(L["total_bytes"])), ("repos", str(L["repos"])),
             ("commits (90d)", f"{L['matched']} / {L['recent_commits']}")]
    yy = 366
    for k, v in facts:
        s += txt(x, yy, k, 18, MUTED) + txt(x + 270, yy, v, 20, INK, "end", 700)
        s += f'<line x1="{x}" y1="{yy+14}" x2="{x+270}" y2="{yy+14}" stroke="{LINE}" stroke-width="2"/>'
        yy += 46
    ly = h - 58
    s += f'<rect x="40" y="{ly}" width="26" height="14" rx="3" fill="{ACCENT}"/>' + txt(76, ly + 13, "last 90d", 17, MUTED)
    s += f'<rect x="190" y="{ly-3}" width="3" height="20" fill="{INK}"/>' + txt(204, ly + 13, "before (275d)", 17, MUTED)
    s += f'<rect x="372" y="{ly}" width="26" height="14" rx="3" fill="none" stroke="{BLUE}" stroke-width="2.4"/>' + txt(408, ly + 13, "all my code", 17, MUTED)
    s += txt(40, h - 20, "commits split by repo language, max 4 a day. HTML, CSS and notebooks left out." + (" Stale." if stale else ""), 15, FAINT)
    return s + "</svg>"


def hexmix(a, b, t):
    ca, cb = _rgb(a), _rgb(b)
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def slot_name(d, h):
    return f"{DAYS[d]} {h*3:02d}-{h*3+3:02d}h"


def heat_svg(H, stale, dancer=None):
    w, h = 1000, 640
    s = svg_open(w, h, "Heatmap of weekday against hour: where my recent commits grew or shrank compared with before.")
    s += panel(w, h)
    s += txt(40, 58, "WHEN I SHIP", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(40, 90, "where my commits moved: last 90d vs the 275d before", 19, MUTED)
    if not H:
        s += txt(w / 2, h / 2 + 10, "waiting for more commits", 24, MUTED, "middle")
        return s + "</svg>"
    s += dancer_tag(dancer, w - 40 - 110, 14, 110)
    X0, Y0, CW, RH, G = 120, 150, 66, 56, 4
    top = max(max(abs(v) for v in row) for row in H["diff"]) or 1e-9
    for hcol in range(8):
        s += txt(X0 + hcol * (CW + G) + CW / 2, Y0 - 12, f"{hcol*3:02d}", 17, MUTED, "middle")
    for d in range(7):
        y = Y0 + d * (RH + G)
        s += txt(40, y + RH / 2 + 7, DAYS[d], 20, INK, weight=700)
        for hcol in range(8):
            v = H["diff"][d][hcol]
            t = min(abs(v) / top, 1.0) ** 0.75
            col = hexmix(CARD2, ACCENT if v > 0 else BLUE, t)
            x = X0 + hcol * (CW + G)
            s += f'<rect x="{x}" y="{y}" width="{CW}" height="{RH}" rx="7" fill="{col}"/>'
            if abs(v) >= 0.5 * top:
                s += txt(x + CW / 2, y + RH / 2 + 6, f"{v*100:+.1f}", 16, "#FFFFFF", "middle", 700)
    x = 696
    s += txt(x, 200, "MOVED", 22, MUTED, weight=700, extra='letter-spacing="3"')
    s += txt(x, 274, f"{H['shift']*100:.0f}%", 80, INK, weight=700)
    s += txt(x, 308, "of my commits landed in", 18, MUTED)
    s += txt(x, 332, "a new time slot", 18, MUTED)
    rows = [("most gained", slot_name(H["gain"][1], H["gain"][2])),
            ("most lost", slot_name(H["drop"][1], H["drop"][2])),
            ("busiest now", slot_name(H["busiest"][1], H["busiest"][2]))]
    yy = 392
    for k, v in rows:
        s += txt(x, yy, k, 18, MUTED) + txt(x + 270, yy, v, 19, INK, "end", 700)
        s += f'<line x1="{x}" y1="{yy+14}" x2="{x+270}" y2="{yy+14}" stroke="{LINE}" stroke-width="2"/>'
        yy += 46
    ly = h - 58
    s += f'<rect x="40" y="{ly}" width="26" height="14" rx="3" fill="{BLUE}"/>' + txt(76, ly + 13, "less than before", 17, MUTED)
    s += f'<rect x="270" y="{ly}" width="26" height="14" rx="3" fill="{CARD2}" stroke="{LINE}"/>' + txt(306, ly + 13, "same", 17, MUTED)
    s += f'<rect x="390" y="{ly}" width="26" height="14" rx="3" fill="{ACCENT}"/>' + txt(426, ly + 13, "more than before", 17, MUTED)
    s += txt(40, h - 20, "cells show the change in share of commits, in percentage points. IST, max 4 a day." + (", stale" if stale else ""), 15, FAINT)
    return s + "</svg>"


def card_svg(kind, p, stale=False, dancer=None):
    w = 1000
    h = 176 if kind == "lab" else 224
    d = 0 if kind == "lab" else 24                       # shifts the text down so it stays centred in the taller card
    s = svg_open(w, h, f"{kind} card")
    s += f'<defs><clipPath id="cp"><rect x="1.5" y="1.5" width="{w-3}" height="{h-3}" rx="22"/></clipPath></defs>'
    s += panel(w, h)
    if kind == "psiwatch":
        s += f'<rect x="1" y="1" width="12" height="{h-2}" fill="{ACCENT}" clip-path="url(#cp)"/>'
        s += txt(48, 66 + d, "psiwatch", 42, INK, weight=700, cls="s")
        s += txt(48, 102 + d, "Zero-dependency drift detection for ML.", 21, MUTED, cls="s")
        s += txt(48, 144 + d, "$ pip install psiwatch", 23, ACCENT, weight=700)
        s += dancer_tag(dancer, 506, 14, 196)
        x = w - 40
        ver = p.get("version")
        s += txt(x, 66 + d, f"v{ver}" if ver else "on PyPI", 36, INK, "end", 700)
        facts = []
        if p.get("zero_deps"):
            facts.append("0 runtime deps")
        if p.get("released"):
            facts.append("released " + fmt_date(p["released"]))
        if p.get("last_month"):
            facts.append(f"{p['last_month']:,} installs / 30d")
        if p.get("stars"):
            facts.append(f"{p['stars']} stars")
        for i, f in enumerate(facts[:3]):
            s += txt(x, 100 + d + i * 28, f, 19, MUTED, "end")
        if not facts:
            s += txt(x, 100 + d, "pypi.org/project/psiwatch", 19, MUTED, "end")
    elif kind == "naeris":      # featured repo card (file name kept so the README refresh keeps working)
        name = p.get("name", "lora-img2img-kit")
        s += f'<rect x="1" y="1" width="12" height="{h-2}" fill="{BLUE}" clip-path="url(#cp)"/>'
        s += txt(48, 66 + d, name, 42, INK, weight=700, cls="s")
        s += txt(48, 102 + d, (p.get("desc") or "Open-source repo.")[:34], 21, MUTED, cls="s")
        s += txt(48, 144 + d, f"{USER}/{name}"[:32], 23, BLUE, weight=700)
        s += txt(w - 40, 66 + d, "view repo >", 26, BLUE, "end", 700)
        s += dancer_tag(dancer, 462, 14, 196)
    else:                       # lab card: my other public repos
        repos = p.get("repos") or []
        s += f'<rect x="1" y="1" width="12" height="{h-2}" fill="{LINE}" clip-path="url(#cp)"/>'
        s += txt(48, 66, "in the lab", 42, INK if repos else FAINT, weight=700, cls="s")
        if not repos:
            s += f'<rect x="48" y="88" width="330" height="22" rx="5" fill="{LINE}"/>'
            s += f'<rect x="48" y="122" width="210" height="22" rx="5" fill="{LINE}"/>'
            s += txt(w - 40, 66, "not announced", 22, FAINT, "end")
        else:
            s += txt(w - 40, 66, f"{p.get('total', len(repos))} more public repos", 22, MUTED, "end")
            for i, r in enumerate(repos[:4]):
                cx = 48 + (i % 2) * 470
                cy = 112 + (i // 2) * 34
                s += txt(cx, cy, r["name"][:22], 22, INK, weight=700)
                if r.get("lang"):
                    s += txt(cx + 430, cy, r["lang"][:12], 17, MUTED, "end")
    return s + "</svg>"


# ======================================================================
# main
# ======================================================================
def write(name, content):
    os.makedirs(ASSETS, exist_ok=True)
    with open(os.path.join(ASSETS, name), "w", encoding="utf-8") as f:
        f.write(content)


def main():
    now = datetime.fromisoformat(os.environ["PROFILE_NOW"]).astimezone(IST) if os.getenv("PROFILE_NOW") else datetime.now(IST)   # PROFILE_NOW is only for tests
    state = {}
    if os.path.exists(STATE):
        try:
            state = json.load(open(STATE, encoding="utf-8"))
        except Exception:
            state = {}
    stale = False

    # --- commit memory: union of everything seen, keyed by sha; a bad or partial search can never shrink it
    mem = dict(state.get("commits") or {})
    if not mem and state.get("times"):                       # migrate the old list-of-times state
        mem = {"t:" + t: t for t in state["times"]}
    commit_repos = dict(state.get("commit_repos") or {})
    got = fetch_commit_times(now)
    fetched_ids, new, missing = set(), 0, []
    flags = "fetch failed"
    if got:
        items = got["items"]
        pseudo = {}
        for k, v in mem.items():
            if k.startswith("t:"):
                pseudo.setdefault(v, []).append(k)
        for it in items:
            sha, iso = it[0], it[1]
            if len(it) > 2 and it[2]:
                commit_repos[sha] = it[2]
            fetched_ids.add(sha)
            if sha in mem:
                continue
            if pseudo.get(iso):                              # migrated entry for the same commit: replace it
                del mem[pseudo[iso].pop()]
            else:
                new += 1
            mem[sha] = iso
        floor = datetime.fromisoformat(min(it[1] for it in items)) if (got["capped"] and items) else None
        missing = [k for k, v in mem.items() if not k.startswith("t:") and k not in fetched_ids
                   and (floor is None or datetime.fromisoformat(v) >= floor)]
        flags = (f"api_total={got['total']} incomplete={got['incomplete']} partial={got['partial']} "
                 f"capped={got['capped']}")
    else:
        stale = bool(mem)
    cut = now - timedelta(days=RECENT_DAYS + BASELINE_DAYS)
    mem = {k: v for k, v in mem.items() if datetime.fromisoformat(v) >= cut}
    state["commits"] = mem
    state["commit_repos"] = {k: v for k, v in commit_repos.items() if k in mem}
    state.pop("times", None)
    state["capped"] = bool(got and got["capped"])
    times = list(mem.values())
    print(f"[commits] fetched={len(fetched_ids)} new={new} remembered={len(mem)} "
          f"missing-from-search={len(missing)} | {flags}")

    daily = fetch_daily(now)
    if daily:
        state["daily"] = daily
    else:
        stale = stale or "daily" in state
    daily = state.get("daily")

    proj = fetch_projects()
    old = state.get("projects", {}).get("psiwatch", {})
    for k, v in proj["psiwatch"].items():
        if v is not None:
            old[k] = v
    state["projects"] = {"psiwatch": old}

    rl = fetch_repo_languages()
    lang_stale = False
    if rl:
        state["repo_langs"] = rl
    else:
        lang_stale = "repo_langs" in state
    # never publish repo names: state.json lives on the `assets` branch
    state["repo_langs"] = {alias(k): v for k, v in state.get("repo_langs", {}).items()}
    state["commit_repos"] = {k: alias(v) for k, v in state["commit_repos"].items()}
    lang = analyse_languages(state.get("repo_langs"), state["commit_repos"], mem, now)
    if lang:
        print(f"[languages] repos={lang['repos']} recent commits matched={lang['matched']}/{lang['recent_commits']} "
              f"psi={None if lang['psi'] is None else round(lang['psi'], 3)}")
    else:
        print("[languages] no repo language data yet")

    data = analyse(times, now)
    data["capped"] = bool(state.get("capped"))
    state["scan"] = now.isoformat()
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(state, open(STATE, "w", encoding="utf-8"), indent=1)

    clip = pick_clip(data["psi"], now)
    print(f"[picks] scan={now:%Y-%m-%d %H:%M} run={run_index(now)} header={clip} dancers={dancer_names(now)}")
    write("header.svg", header_svg(data, daily, stale, now, clip))
    write("drift-clock.svg", clock_svg(data, stale))
    write("control-chart.svg", control_svg(daily, stale, lambda size: dancer_for(2, now, size)))
    write("language-chart.svg", lang_svg(lang, lang_stale, dancer_for(3, now, 120)))
    heat = analyse_heat(mem, now)
    print("[heatmap] " + ("not enough commits yet" if not heat else
          f"moved={heat['shift']*100:.1f}% gain={slot_name(heat['gain'][1], heat['gain'][2])} "
          f"drop={slot_name(heat['drop'][1], heat['drop'][2])}"))
    write("heatmap.svg", heat_svg(heat, stale, dancer_for(4, now, 110)))
    write("card-psiwatch.svg", card_svg("psiwatch", old, dancer=dancer_for(1, now, 196)))
    pub = list(PUBLIC) or list(state.get("public_repos") or [])
    if PUBLIC:
        state["public_repos"] = pub
        json.dump(state, open(STATE, "w", encoding="utf-8"), indent=1)
    feat = next((r for r in pub if r["name"].lower() == FEATURED), {})
    others = sorted((r for r in pub if r["name"].lower() not in (FEATURED, "psiwatch")), key=lambda r: r["pushed"], reverse=True)
    write("card-naeris.svg", card_svg("naeris", {"name": feat.get("name", "lora-img2img-kit"), "desc": feat.get("desc", "")},
                                     dancer=dancer_for(0, now, 196)))
    write("card-lab.svg", card_svg("lab", {"repos": others[:4], "total": len(others)}))
    print(f"ok  psi={data['psi']}  recent={data['n_recent']}  base={data['n_base']}  stale={stale}  clip={clip}")


if __name__ == "__main__":
    main()
