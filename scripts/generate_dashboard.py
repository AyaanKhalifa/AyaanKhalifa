#!/usr/bin/env python3
"""Generate custom Luxury Neon Dark SVG dashboard cards for AyaanKhalifa's GitHub profile."""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = "AyaanKhalifa"
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

LANG_COLORS = {
    "JavaScript": "#F7DF1E",
    "TypeScript": "#38BDF8",
    "PHP": "#A855F7",
    "Python": "#00D4FF",
    "Dart": "#22D3EE",
    "HTML": "#FF6B6B",
    "CSS": "#818CF8",
    "PLpgSQL": "#34D399",
    "C++": "#F472B6",
    "Java": "#FB923C",
}

DEFAULT_LANG_COLOR = "#C084FC"


def github_request(url: str, token: str | None = None, payload: dict[str, Any] | None = None) -> Any:
    """Perform a GitHub REST or GraphQL API request with optional bearer token."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-Dashboard-Generator",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if payload is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_graphql_telemetry(token: str) -> dict[str, Any] | None:
    """Fetch exact contributions and per-repo language bytes in one GraphQL call."""
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          totalRepositoryContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
                date
              }
            }
          }
        }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          nodes {
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node {
                  name
                }
              }
            }
          }
        }
      }
    }
    """
    try:
        res = github_request(
            "https://api.github.com/graphql",
            token=token,
            payload={"query": query, "variables": {"login": USERNAME}},
        )
        return res.get("data", {}).get("user")
    except Exception:
        return None


def collect_telemetry() -> dict[str, Any]:
    """Gather user profile, repositories, language bytes, and activity waveform data."""
    token = os.environ.get("GITHUB_TOKEN") or None
    user = github_request(f"https://api.github.com/users/{USERNAME}", token=token)
    repos = github_request(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed",
        token=token,
    )

    non_fork_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in non_fork_repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in non_fork_repos)
    live_apps = [r for r in non_fork_repos if r.get("homepage")]

    gql_data = fetch_graphql_telemetry(token) if token else None
    lang_bytes: dict[str, int] = {}

    if gql_data and gql_data.get("repositories"):
        for node in gql_data["repositories"].get("nodes", []):
            for edge in node.get("languages", {}).get("edges", []):
                lname = edge["node"]["name"]
                lang_bytes[lname] = lang_bytes.get(lname, 0) + int(edge["size"])
    else:
        for repo in non_fork_repos:
            lang_url = repo.get("languages_url")
            fetched = False
            if lang_url:
                try:
                    langs = github_request(lang_url, token=token)
                    for name, size in langs.items():
                        lang_bytes[name] = lang_bytes.get(name, 0) + int(size)
                    fetched = True
                except Exception:
                    fetched = False
            if not fetched and repo.get("language") and int(repo.get("size", 0)) > 0:
                # Fallback to repo size in bytes when unauthenticated REST hits rate limit
                primary = repo["language"]
                lang_bytes[primary] = lang_bytes.get(primary, 0) + int(repo["size"]) * 1024

    total_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    top_langs = [
        {
            "name": name,
            "bytes": size,
            "pct": (size / total_bytes) * 100.0,
            "color": LANG_COLORS.get(name, DEFAULT_LANG_COLOR),
        }
        for name, size in sorted_langs[:6]
    ]

    recent_repos = [r for r in non_fork_repos if r.get("name") != USERNAME][:5]

    contributions = gql_data.get("contributionsCollection") if gql_data else None
    wave_points: list[tuple[str, int]] = []
    metric_label = "ACTIVE REPOS"
    metric_value = str(len(non_fork_repos))

    if contributions:
        cal = contributions.get("contributionCalendar", {})
        total_contribs = int(cal.get("totalContributions", 0))
        metric_label = "YTD CONTRIBS"
        metric_value = f"{total_contribs:,}"
        weeks = cal.get("weeks", [])[-16:]
        for w in weeks:
            days = w.get("contributionDays", [])
            w_sum = sum(int(d.get("contributionCount", 0)) for d in days)
            label = days[0]["date"][5:] if days else ""
            wave_points.append((label, w_sum))
    else:
        # Build real 12-month activity pulse from repository creation/push history
        now = dt.datetime.now(dt.timezone.utc)
        month_buckets: dict[str, int] = {}
        for i in range(11, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            key = f"{y:04d}-{m:02d}"
            month_buckets[key] = 0

        for r in non_fork_repos:
            for ts_key in ("pushed_at", "created_at"):
                raw_ts = r.get(ts_key)
                if raw_ts and raw_ts[:7] in month_buckets:
                    month_buckets[raw_ts[:7]] += 2 if ts_key == "pushed_at" else 1

        for ym, count in month_buckets.items():
            dt_obj = dt.datetime.strptime(ym, "%Y-%m")
            wave_points.append((dt_obj.strftime("%b").upper(), count))

        metric_label = "CODE VOLUME"
        metric_value = f"{total_bytes / (1024 * 1024):.1f} MB"

    return {
        "user": user,
        "public_repos": int(user.get("public_repos", len(repos))),
        "live_apps_count": len(live_apps),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "total_bytes": total_bytes,
        "top_langs": top_langs,
        "recent_repos": recent_repos,
        "wave_points": wave_points,
        "metric_label": metric_label,
        "metric_value": metric_value,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def format_size(num_bytes: int) -> str:
    """Format byte count into human-readable KB or MB string."""
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    return f"{num_bytes / 1024:.0f} KB"


def format_date_short(iso_str: str | None) -> str:
    """Format ISO timestamp as 'Dec 04'."""
    if not iso_str:
        return "Recent"
    try:
        parsed = dt.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return parsed.strftime("%b %d")
    except ValueError:
        return iso_str[:10]


def esc(text: Any) -> str:
    """Escape XML special characters safely."""
    return html.escape(str(text or ""), quote=True)


def render_hud_header(data: dict[str, Any]) -> str:
    """Render the animated JARVIS // AYAAN.SYS Luxury Neon Dark command header SVG."""
    repo_count = data["public_repos"]
    live_count = data["live_apps_count"]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" fill="none">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#04050D"/>
      <stop offset="55%" stop-color="#080A18"/>
      <stop offset="100%" stop-color="#0C0F22"/>
    </linearGradient>
    <linearGradient id="neonMain" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#A855F7"/>
      <stop offset="50%" stop-color="#00D4FF"/>
      <stop offset="100%" stop-color="#FF2D78"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#EEF2FF"/>
      <stop offset="45%" stop-color="#C084FC"/>
      <stop offset="100%" stop-color="#00D4FF"/>
    </linearGradient>
    <linearGradient id="borderGlow" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0.75"/>
      <stop offset="50%" stop-color="#00D4FF" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="#FF2D78" stop-opacity="0.65"/>
    </linearGradient>
    <radialGradient id="orbViolet" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#7C3AED" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="orbCyan" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#00D4FF" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#00D4FF" stop-opacity="0"/>
    </radialGradient>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
      <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#7C3AED" stroke-opacity="0.09" stroke-width="1"/>
    </pattern>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="4" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <clipPath id="cardClip">
      <rect x="2" y="2" width="1196" height="316" rx="22"/>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
    .pulse {{ animation: pulseAnim 2.2s ease-in-out infinite; }}
    .blink {{ animation: blinkAnim 1.1s step-end infinite; }}
    .scan {{ animation: scanAnim 5.5s linear infinite; }}
    @keyframes pulseAnim {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes blinkAnim {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0; }} }}
    @keyframes scanAnim {{ 0% {{ transform: translateY(-20px); opacity: 0; }} 15% {{ opacity: 0.5; }} 85% {{ opacity: 0.5; }} 100% {{ transform: translateY(330px); opacity: 0; }} }}
  </style>

  <!-- Base Canvas & Grid -->
  <g clip-path="url(#cardClip)">
    <rect x="2" y="2" width="1196" height="316" rx="22" fill="url(#bgGrad)"/>
    <rect x="2" y="2" width="1196" height="316" fill="url(#grid)"/>
    <circle cx="190" cy="60" r="260" fill="url(#orbViolet)"/>
    <circle cx="1020" cy="180" r="240" fill="url(#orbCyan)"/>
    <!-- Subtle HUD Scanline -->
    <rect class="scan" x="0" y="0" width="1200" height="2" fill="url(#neonMain)" opacity="0.35"/>
  </g>

  <!-- Outer Neon Border & HUD Corner Brackets -->
  <rect x="2" y="2" width="1196" height="316" rx="22" stroke="url(#borderGlow)" stroke-width="1.5"/>
  <path d="M 26 2 L 60 2 M 2 26 L 2 60" stroke="#00D4FF" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 1140 2 L 1174 2 M 1198 26 L 1198 60" stroke="#A855F7" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 26 318 L 60 318 M 2 260 L 2 294" stroke="#A855F7" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 1140 318 L 1174 318 M 1198 260 L 1198 294" stroke="#FF2D78" stroke-width="2.5" stroke-linecap="round"/>

  <!-- Top Telemetry Bar -->
  <rect x="44" y="30" width="320" height="28" rx="14" fill="#0C0F22" stroke="#7C3AED" stroke-opacity="0.4"/>
  <text x="62" y="48" class="mono" font-size="11.5" fill="#C084FC" letter-spacing="1.6">SYS.ID // AYAAN.KHALIFA · VNSGU</text>

  <rect x="380" y="30" width="272" height="28" rx="14" fill="#071A1B" stroke="#10B981" stroke-opacity="0.45"/>
  <circle cx="399" cy="44" r="4.5" fill="#10B981" class="pulse" filter="url(#glow)"/>
  <text x="413" y="48" class="mono" font-size="11" fill="#6EE7B7" letter-spacing="1">ONLINE · OPEN TO WORK &amp; COLLAB</text>

  <!-- Hero Identity -->
  <text x="46" y="130" class="disp" font-size="60" font-weight="800" letter-spacing="-1.5" fill="url(#titleGrad)" filter="url(#glow)">Ayaan Khalifa</text>
  <text x="48" y="168" class="disp" font-size="21" font-weight="600" fill="#EEF2FF">Full-Stack Developer &amp; <tspan fill="#00D4FF">Agentic AI Engineer</tspan></text>
  <text x="48" y="198" class="mono" font-size="13.5" fill="#8892B4">Architecting React/PHP/Python ecosystems &amp; autonomous AI agents (Jarvis · EDITH) · Gujarat, IN</text>

  <!-- Interactive-style Terminal Command Readout -->
  <rect x="46" y="226" width="760" height="58" rx="12" fill="#050712" stroke="#7C3AED" stroke-opacity="0.35"/>
  <circle cx="68" cy="244" r="4" fill="#FF2D78"/>
  <circle cx="82" cy="244" r="4" fill="#FFB700"/>
  <circle cx="96" cy="244" r="4" fill="#10B981"/>
  <text x="114" y="248" class="mono" font-size="10.5" fill="#64748B">jarvis-core — zsh — {repo_count} repos · {live_count} live deployments</text>
  <text x="64" y="271" class="mono" font-size="13.5" fill="#C084FC">&gt; <tspan fill="#EEF2FF">ayaankhalifa.deploy(</tspan><tspan fill="#00D4FF">"React · Python · PHP · FastAPI · LLMs"</tspan><tspan fill="#EEF2FF">)</tspan></text>
  <rect x="576" y="259" width="8" height="14" rx="1.5" fill="#00D4FF" class="blink"/>

  <!-- Right Orbital JARVIS Neural Core -->
  <g transform="translate(1015, 164)">
    <circle cx="0" cy="0" r="108" stroke="#7C3AED" stroke-opacity="0.22" stroke-width="1"/>
    <circle cx="0" cy="0" r="96" stroke="#00D4FF" stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="16 10 4 10">
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="18s" repeatCount="indefinite"/>
    </circle>
    <circle cx="0" cy="0" r="76" stroke="#A855F7" stroke-opacity="0.65" stroke-width="2" stroke-dasharray="45 18 12 18">
      <animateTransform attributeName="transform" type="rotate" from="360 0 0" to="0 0 0" dur="12s" repeatCount="indefinite"/>
    </circle>
    <circle cx="0" cy="0" r="54" stroke="#FF2D78" stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="8 8">
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="9s" repeatCount="indefinite"/>
    </circle>

    <!-- Orbiting Satellites -->
    <g>
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="10s" repeatCount="indefinite"/>
      <circle cx="96" cy="0" r="5" fill="#00D4FF" filter="url(#glow)"/>
      <circle cx="-96" cy="0" r="4" fill="#FF2D78" filter="url(#glow)"/>
    </g>
    <g>
      <animateTransform attributeName="transform" type="rotate" from="180 0 0" to="-180 0 0" dur="7s" repeatCount="indefinite"/>
      <circle cx="0" cy="-76" r="4.5" fill="#FFB700" filter="url(#glow)"/>
    </g>

    <!-- Core Emblem -->
    <circle cx="0" cy="0" r="38" fill="#0C0F22" stroke="url(#neonMain)" stroke-width="2"/>
    <text x="0" y="6" text-anchor="middle" class="mono" font-size="20" font-weight="700" fill="#EEF2FF">&lt;AK/&gt;</text>
    <text x="0" y="128" text-anchor="middle" class="mono" font-size="10.5" fill="#8892B4" letter-spacing="2">NEURAL CORE v2.6</text>
  </g>
</svg>
"""


def render_telemetry_bento(data: dict[str, Any]) -> str:
    """Render 3-panel Live Telemetry, Language DNA, and Ship Log Bento SVG."""
    # Panel 1 KPI values
    kpis = [
        ("PUBLIC REPOS", str(data["public_repos"]), "GitHub Cloud", "#A855F7", 0.86),
        ("LIVE DEPLOYED", f"{data['live_apps_count']}+", "Vercel & Web", "#00D4FF", 0.82),
        (data["metric_label"], data["metric_value"], "Verified Data", "#FFB700", 0.78),
        ("INTERNSHIP", "120h", "Thats End Tech", "#FF2D78", 0.92),
    ]

    kpi_svg = []
    for idx, (label, val, sub, color, ratio) in enumerate(kpis):
        col = idx % 2
        row = idx // 2
        kx = 24 + col * 158
        ky = 74 + row * 144
        r = 17
        circ = 2 * math.pi * r
        dash = circ * ratio
        kpi_svg.append(
            f'<rect x="{kx}" y="{ky}" width="144" height="128" rx="14" fill="#0B0E20" stroke="{color}" stroke-opacity="0.28"/>'
            f'<text x="{kx+14}" y="{ky+24}" class="mono" font-size="9.5" fill="#8892B4" letter-spacing="1.2">{esc(label)}</text>'
            f'<circle cx="{kx+116}" cy="{ky+68}" r="{r}" stroke="#1E2342" stroke-width="4"/>'
            f'<circle cx="{kx+116}" cy="{ky+68}" r="{r}" stroke="{color}" stroke-width="4" stroke-linecap="round" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 {kx+116} {ky+68})"/>'
            f'<text x="{kx+14}" y="{ky+76}" class="disp" font-size="22" font-weight="800" fill="#EEF2FF">{esc(val)}</text>'
            f'<text x="{kx+14}" y="{ky+110}" class="mono" font-size="10" fill="{color}">{esc(sub)}</text>'
        )

    # Panel 2 Language DNA bars
    lang_svg = []
    bar_max_w = 356
    for idx, lang in enumerate(data["top_langs"]):
        ly = 82 + idx * 48
        pct = lang["pct"]
        fill_w = max(14.0, (pct / 100.0) * bar_max_w)
        color = lang["color"]
        size_lbl = format_size(lang["bytes"])
        lang_svg.append(
            f'<circle cx="404" cy="{ly+6}" r="4.5" fill="{color}"/>'
            f'<text x="416" y="{ly+10}" class="disp" font-size="13.5" font-weight="600" fill="#EEF2FF">{esc(lang["name"])}</text>'
            f'<text x="752" y="{ly+10}" text-anchor="end" class="mono" font-size="11.5" fill="#8892B4">{size_lbl} · <tspan fill="{color}" font-weight="700">{pct:.1f}%</tspan></text>'
            f'<rect x="398" y="{ly+20}" width="{bar_max_w}" height="8" rx="4" fill="#131730"/>'
            f'<rect x="398" y="{ly+20}" width="{fill_w:.1f}" height="8" rx="4" fill="{color}" opacity="0.92">'
            f'<animate attributeName="width" from="0" to="{fill_w:.1f}" dur="1.1s" fill="freeze"/>'
            f'</rect>'
        )

    # Panel 3 Recent Ship Log
    ship_svg = []
    for idx, repo in enumerate(data["recent_repos"]):
        ry = 76 + idx * 58
        name = repo.get("name", "repo")
        lang = repo.get("language") or "Code"
        lcolor = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
        pushed = format_date_short(repo.get("pushed_at"))
        has_live = bool(repo.get("homepage"))
        badge_bg = "#07201B" if has_live else "#161936"
        badge_stroke = "#10B981" if has_live else "#7C3AED"
        badge_txt = "LIVE" if has_live else "REPO"
        badge_fg = "#6EE7B7" if has_live else "#C084FC"

        ship_svg.append(
            f'<rect x="816" y="{ry}" width="360" height="46" rx="11" fill="#0B0E20" stroke="#7C3AED" stroke-opacity="0.22"/>'
            f'<circle cx="834" cy="{ry+23}" r="4" fill="{lcolor}"/>'
            f'<text x="847" y="{ry+20}" class="disp" font-size="13.5" font-weight="700" fill="#EEF2FF">{esc(name[:20])}</text>'
            f'<text x="847" y="{ry+36}" class="mono" font-size="10.5" fill="#8892B4">{esc(lang)} · pushed {esc(pushed)}</text>'
            f'<rect x="1112" y="{ry+12}" width="50" height="22" rx="11" fill="{badge_bg}" stroke="{badge_stroke}" stroke-opacity="0.5"/>'
            f'<text x="1137" y="{ry+26.5}" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{badge_fg}">{badge_txt}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 390" width="1200" height="390" fill="none">
  <defs>
    <linearGradient id="panelBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060814"/>
      <stop offset="100%" stop-color="#0A0D1F"/>
    </linearGradient>
    <linearGradient id="accentV" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED"/>
      <stop offset="100%" stop-color="#00D4FF"/>
    </linearGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
  </style>

  <!-- Card 1: Telemetry -->
  <rect x="2" y="2" width="350" height="386" rx="20" fill="url(#panelBg)" stroke="#7C3AED" stroke-opacity="0.35" stroke-width="1.5"/>
  <rect x="24" y="22" width="8" height="8" rx="2" fill="#A855F7"/>
  <text x="40" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">SYSTEM TELEMETRY</text>
  <text x="24" y="49" class="mono" font-size="10.5" fill="#64748B">REAL-TIME GITHUB SNAPSHOT</text>
  {''.join(kpi_svg)}

  <!-- Card 2: Language DNA -->
  <rect x="372" y="2" width="408" height="386" rx="20" fill="url(#panelBg)" stroke="#00D4FF" stroke-opacity="0.32" stroke-width="1.5"/>
  <rect x="398" y="22" width="8" height="8" rx="2" fill="#00D4FF"/>
  <text x="414" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">LANGUAGE DNA MATRIX</text>
  <text x="398" y="49" class="mono" font-size="10.5" fill="#64748B">BYTE-WEIGHTED ACROSS ALL PUBLIC REPOS</text>
  {''.join(lang_svg)}

  <!-- Card 3: Recent Ship Log -->
  <rect x="798" y="2" width="400" height="386" rx="20" fill="url(#panelBg)" stroke="#FF2D78" stroke-opacity="0.32" stroke-width="1.5"/>
  <rect x="820" y="22" width="8" height="8" rx="2" fill="#FF2D78"/>
  <text x="836" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">RECENT SHIP LOG</text>
  <text x="820" y="49" class="mono" font-size="10.5" fill="#64748B">LATEST PUSHES &amp; LIVE DEPLOYMENTS</text>
  {''.join(ship_svg)}
</svg>
"""


def render_architecture_matrix() -> str:
    """Render the Agentic AI Core, Full-Stack Ecosystem, and Skill Radar Bento SVG."""
    # Radar pentagon points centered at (1000, 178), radius 88
    cx, cy, max_r = 1000, 178, 86
    skills = [
        ("React / UI", 0.95, "#00D4FF"),
        ("Prompt AI", 0.92, "#A855F7"),
        ("Python/PHP", 0.90, "#C084FC"),
        ("Databases", 0.86, "#FFB700"),
        ("Dart / Apps", 0.78, "#FF2D78"),
    ]

    grid_polys = []
    for scale in (0.35, 0.65, 1.0):
        pts = []
        for i in range(len(skills)):
            ang = -math.pi / 2 + i * (2 * math.pi / len(skills))
            pts.append(f"{cx + max_r * scale * math.cos(ang):.1f},{cy + max_r * scale * math.sin(ang):.1f}")
        grid_polys.append(
            f'<polygon points="{" ".join(pts)}" fill="none" stroke="#7C3AED" stroke-opacity="0.25" stroke-width="1"/>'
        )

    axis_lines = []
    data_pts = []
    dot_nodes = []
    labels = []
    for i, (sname, val, scolor) in enumerate(skills):
        ang = -math.pi / 2 + i * (2 * math.pi / len(skills))
        ax = cx + max_r * math.cos(ang)
        ay = cy + max_r * math.sin(ang)
        px = cx + max_r * val * math.cos(ang)
        py = cy + max_r * val * math.sin(ang)
        lx = cx + (max_r + 34) * math.cos(ang)
        ly = cy + (max_r + 22) * math.sin(ang)
        anchor = "middle"
        if math.cos(ang) > 0.25:
            anchor = "start"
            lx -= 12
        elif math.cos(ang) < -0.25:
            anchor = "end"
            lx += 12

        axis_lines.append(f'<line x1="{cx}" y1="{cy}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="#7C3AED" stroke-opacity="0.25"/>')
        data_pts.append(f"{px:.1f},{py:.1f}")
        dot_nodes.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{scolor}" stroke="#04050D" stroke-width="1.5"/>')
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="mono" font-size="10.5" fill="#EEF2FF">{esc(sname)}</text>'
            f'<text x="{lx:.1f}" y="{ly+13:.1f}" text-anchor="{anchor}" class="mono" font-size="9.5" fill="{scolor}">{int(val*100)}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" fill="none">
  <defs>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060814"/>
      <stop offset="100%" stop-color="#0C0F22"/>
    </linearGradient>
    <linearGradient id="radarFill" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#00D4FF" stop-opacity="0.35"/>
    </linearGradient>
    <linearGradient id="flowGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#A855F7"/>
      <stop offset="100%" stop-color="#00D4FF"/>
    </linearGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
  </style>

  <!-- Card 1: Agentic AI Core -->
  <rect x="2" y="2" width="384" height="316" rx="20" fill="url(#cardBg)" stroke="#A855F7" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="26" y="34" class="mono" font-size="12" font-weight="700" fill="#C084FC" letter-spacing="1.6">01 // AGENTIC AI PIPELINE</text>
  <text x="26" y="54" class="mono" font-size="10.5" fill="#64748B">JARVIS &amp; EDITH MULTI-AGENT ARCHITECTURE</text>

  <!-- Animated Node Flow -->
  <path id="aiFlow1" d="M 94 114 C 145 114, 145 154, 194 154" stroke="url(#flowGrad)" stroke-width="2" stroke-opacity="0.55"/>
  <path id="aiFlow2" d="M 94 196 C 145 196, 145 154, 194 154" stroke="#FF2D78" stroke-width="2" stroke-opacity="0.45"/>
  <path id="aiFlow3" d="M 274 154 L 320 154" stroke="#00D4FF" stroke-width="2" stroke-opacity="0.65"/>

  <circle r="4" fill="#00D4FF">
    <animateMotion dur="2.2s" repeatCount="indefinite" path="M 94 114 C 145 114, 145 154, 194 154"/>
  </circle>
  <circle r="4" fill="#FF2D78">
    <animateMotion dur="2.6s" repeatCount="indefinite" path="M 94 196 C 145 196, 145 154, 194 154"/>
  </circle>
  <circle r="4" fill="#10B981">
    <animateMotion dur="1.6s" repeatCount="indefinite" path="M 274 154 L 320 154"/>
  </circle>

  <rect x="26" y="92" width="76" height="44" rx="10" fill="#0C0F22" stroke="#7C3AED" stroke-opacity="0.5"/>
  <text x="64" y="112" text-anchor="middle" class="mono" font-size="10" fill="#EEF2FF">PROMPT</text>
  <text x="64" y="126" text-anchor="middle" class="mono" font-size="9" fill="#A855F7">VOICE/TXT</text>

  <rect x="26" y="174" width="76" height="44" rx="10" fill="#0C0F22" stroke="#FF2D78" stroke-opacity="0.5"/>
  <text x="64" y="194" text-anchor="middle" class="mono" font-size="10" fill="#EEF2FF">RAG DB</text>
  <text x="64" y="208" text-anchor="middle" class="mono" font-size="9" fill="#FB7185">CONTEXT</text>

  <rect x="184" y="124" width="96" height="60" rx="14" fill="#121633" stroke="#00D4FF" stroke-opacity="0.7" stroke-width="1.5"/>
  <text x="232" y="150" text-anchor="middle" class="disp" font-size="13" font-weight="700" fill="#00D4FF">JARVIS</text>
  <text x="232" y="168" text-anchor="middle" class="mono" font-size="9.5" fill="#8892B4">LLM AGENT</text>

  <rect x="316" y="128" width="52" height="52" rx="12" fill="#071E1B" stroke="#10B981" stroke-opacity="0.6"/>
  <text x="342" y="152" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="#6EE7B7">ACT</text>
  <text x="342" y="166" text-anchor="middle" class="mono" font-size="8.5" fill="#10B981">API/OS</text>

  <rect x="26" y="246" width="336" height="48" rx="10" fill="#080A18" stroke="#7C3AED" stroke-opacity="0.25"/>
  <text x="40" y="267" class="mono" font-size="10.5" fill="#00D4FF">Python · FastAPI · OpenAI · LangChain · Prompt Chaining</text>
  <text x="40" y="284" class="mono" font-size="10" fill="#8892B4">Autonomous workflows, tool calling &amp; real-time web ops</text>

  <!-- Card 2: Full-Stack Ecosystem -->
  <rect x="404" y="2" width="388" height="316" rx="20" fill="url(#cardBg)" stroke="#00D4FF" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="428" y="34" class="mono" font-size="12" font-weight="700" fill="#00D4FF" letter-spacing="1.6">02 // FULL-STACK MATRIX</text>
  <text x="428" y="54" class="mono" font-size="10.5" fill="#64748B">PRODUCTION WEB &amp; CROSS-PLATFORM STACK</text>

  <rect x="428" y="76" width="340" height="66" rx="12" fill="#0B0E20" stroke="#00D4FF" stroke-opacity="0.3"/>
  <text x="444" y="98" class="mono" font-size="10" font-weight="700" fill="#00D4FF" letter-spacing="1.4">CLIENT LAYER</text>
  <text x="444" y="122" class="disp" font-size="13.5" font-weight="600" fill="#EEF2FF">React 18 · TypeScript · Tailwind · Framer · GSAP</text>

  <rect x="428" y="154" width="340" height="66" rx="12" fill="#0B0E20" stroke="#A855F7" stroke-opacity="0.3"/>
  <text x="444" y="176" class="mono" font-size="10" font-weight="700" fill="#C084FC" letter-spacing="1.4">BACKEND &amp; APIS</text>
  <text x="444" y="200" class="disp" font-size="13.5" font-weight="600" fill="#EEF2FF">PHP · Node.js · Python FastAPI · REST · Vite</text>

  <rect x="428" y="232" width="340" height="66" rx="12" fill="#0B0E20" stroke="#FFB700" stroke-opacity="0.3"/>
  <text x="444" y="254" class="mono" font-size="10" font-weight="700" fill="#FFB700" letter-spacing="1.4">DATA &amp; MOBILE</text>
  <text x="444" y="278" class="disp" font-size="13.5" font-weight="600" fill="#EEF2FF">Firebase · Supabase · MySQL · MongoDB · Flutter</text>

  <!-- Card 3: Skill Radar -->
  <rect x="810" y="2" width="388" height="316" rx="20" fill="url(#cardBg)" stroke="#FF2D78" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="834" y="34" class="mono" font-size="12" font-weight="700" fill="#FB7185" letter-spacing="1.6">03 // CAPABILITY RADAR</text>
  <text x="834" y="54" class="mono" font-size="10.5" fill="#64748B">CORE ENGINEERING PROFICIENCY</text>

  {''.join(grid_polys)}
  {''.join(axis_lines)}
  <!-- Animated Radar Sweep Line -->
  <line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - max_r}" stroke="#00D4FF" stroke-width="2" stroke-opacity="0.65">
    <animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="6s" repeatCount="indefinite"/>
  </line>
  <polygon points="{' '.join(data_pts)}" fill="url(#radarFill)" stroke="#00D4FF" stroke-width="2"/>
  {''.join(dot_nodes)}
  {''.join(labels)}
</svg>
"""


def render_activity_wave(data: dict[str, Any]) -> str:
    """Render a neon oscilloscope activity waveform from real GitHub data."""
    points = data["wave_points"]
    if not points:
        points = [("JAN", 1), ("FEB", 2), ("MAR", 3), ("APR", 2)]

    w_left, w_right = 56, 1144
    w_top, w_bottom = 56, 134
    max_val = max((v for _, v in points), default=1) or 1

    coords: list[tuple[float, float, str, int]] = []
    step = (w_right - w_left) / max(1, len(points) - 1)
    for idx, (lbl, val) in enumerate(points):
        x = w_left + idx * step
        y = w_bottom - ((val / max_val) * (w_bottom - w_top))
        coords.append((x, y, lbl, val))

    # Build smooth cubic bezier path
    path_d = f"M {coords[0][0]:.1f} {coords[0][1]:.1f}"
    for i in range(len(coords) - 1):
        x1, y1, _, _ = coords[i]
        x2, y2, _, _ = coords[i + 1]
        mx = (x1 + x2) / 2
        path_d += f" C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"

    area_d = f"{path_d} L {coords[-1][0]:.1f} {w_bottom + 8} L {coords[0][0]:.1f} {w_bottom + 8} Z"

    nodes_svg = []
    for idx, (x, y, lbl, val) in enumerate(coords):
        show_lbl = len(coords) <= 12 or idx % 2 == 0 or idx == len(coords) - 1
        if val > 0:
            nodes_svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#00D4FF" stroke="#04050D" stroke-width="1.5"/>')
        if show_lbl:
            nodes_svg.append(f'<text x="{x:.1f}" y="156" text-anchor="middle" class="mono" font-size="9.5" fill="#64748B">{esc(lbl)}</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 195" width="1200" height="195" fill="none">
  <defs>
    <linearGradient id="waveBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050712"/>
      <stop offset="100%" stop-color="#0A0E21"/>
    </linearGradient>
    <linearGradient id="waveStroke" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED"/>
      <stop offset="50%" stop-color="#00D4FF"/>
      <stop offset="100%" stop-color="#FF2D78"/>
    </linearGradient>
    <linearGradient id="waveArea" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#00D4FF" stop-opacity="0.32"/>
      <stop offset="60%" stop-color="#7C3AED" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#04050D" stop-opacity="0"/>
    </linearGradient>
    <filter id="wGlow" x="-10%" y="-20%" width="120%" height="140%">
      <feGaussianBlur stdDeviation="3" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
  </style>

  <rect x="2" y="2" width="1196" height="191" rx="20" fill="url(#waveBg)" stroke="#7C3AED" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="28" y="30" class="mono" font-size="11.5" font-weight="700" fill="#EEF2FF" letter-spacing="1.6">SHIP VELOCITY WAVEFORM</text>
  <text x="1172" y="30" text-anchor="end" class="mono" font-size="10.5" fill="#00D4FF">AUTO-SYNCED · {esc(data["generated_at"])}</text>

  <line x1="40" y1="{w_bottom+8}" x2="1160" y2="{w_bottom+8}" stroke="#1E2342" stroke-width="1"/>
  <path d="{area_d}" fill="url(#waveArea)"/>
  <path d="{path_d}" stroke="url(#waveStroke)" stroke-width="3" stroke-linecap="round" filter="url(#wGlow)"/>

  <!-- Traveling Signal Pulse -->
  <circle r="5" fill="#EEF2FF" filter="url(#wGlow)">
    <animateMotion dur="5s" repeatCount="indefinite" path="{path_d}"/>
  </circle>

  {''.join(nodes_svg)}

  <text x="28" y="180" class="mono" font-size="9.5" fill="#8892B4">JARVIS TELEMETRY ENGINE · GITHUB ACTIONS CRON (6H)</text>
  <text x="1172" y="180" text-anchor="end" class="mono" font-size="9.5" fill="#C084FC">AYAANKHALIFA.GITHUB.IO/PORTFOLIO</text>
</svg>
"""


def main() -> None:
    """Generate all dashboard SVG assets into ./assets."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    data = collect_telemetry()

    (ASSETS_DIR / "hud-header.svg").write_text(render_hud_header(data), encoding="utf-8")
    (ASSETS_DIR / "telemetry-bento.svg").write_text(render_telemetry_bento(data), encoding="utf-8")
    (ASSETS_DIR / "architecture-matrix.svg").write_text(render_architecture_matrix(), encoding="utf-8")
    (ASSETS_DIR / "activity-wave.svg").write_text(render_activity_wave(data), encoding="utf-8")
    print(f"Generated 4 SVG dashboard assets for {USERNAME} at {data['generated_at']}")


if __name__ == "__main__":
    main()
