#!/usr/bin/env python3
"""Generate custom Luxury Neon Dark SVG dashboard cards for AyaanKhalifa's GitHub profile."""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = "AyaanKhalifa"
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
CACHE_PATH = Path(__file__).resolve().parent / "telemetry_cache.json"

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
    try:
        user = github_request(f"https://api.github.com/users/{USERNAME}", token=token)
        repos = github_request(
            f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed",
            token=token,
        )
    except Exception:
        if CACHE_PATH.exists():
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            cached["generated_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            return cached
        raise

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

    recent_repos = [
        {"name": r.get("name"), "language": r.get("language"), "pushed_at": r.get("pushed_at"), "homepage": r.get("homepage")}
        for r in non_fork_repos
        if r.get("name") != USERNAME
    ][:5]

    contributions = gql_data.get("contributionsCollection") if gql_data else None
    wave_points: list[tuple[str, int]] = []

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
        now = dt.datetime.now(dt.timezone.utc)
        month_buckets: dict[str, int] = {}
        for i in range(11, -1, -1):
            y = now.year
            m = now.month - i
            while m <= 0:
                m += 12
                y -= 1
            month_buckets[f"{y:04d}-{m:02d}"] = 0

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

    payload = {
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
    CACHE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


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


def render_auto_cursor(
    label: str,
    color: str,
    path_d: str,
    dur: str,
    begin: str = "0s",
    trail: bool = True,
    ripples: list[tuple[int, int, str]] | None = None,
) -> str:
    """Render an autonomous Figma-style multiplayer cursor with comet trail and click ripples."""
    pill_w = max(62, int(len(label) * 6.8 + 18))
    parts: list[str] = []

    if ripples:
        for rx, ry, rbegin in ripples:
            parts.append(
                f'<circle cx="{rx}" cy="{ry}" r="2" stroke="{color}" stroke-width="1.6" fill="none" opacity="0">'
                f'<animate attributeName="r" values="2;22" dur="1.4s" begin="{rbegin}" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0.95;0" dur="1.4s" begin="{rbegin}" repeatCount="indefinite"/>'
                f"</circle>"
            )

    if trail:
        base_s = float(begin.rstrip("s")) if begin.endswith("s") else 0.0
        for tr, topac, offset in [(3.6, 0.5, 0.12), (2.4, 0.28, 0.24)]:
            tdelay = f"{base_s + offset:.2f}s"
            parts.append(
                f'<circle r="{tr}" fill="{color}" opacity="{topac}">'
                f'<animateMotion dur="{dur}" begin="{tdelay}" repeatCount="indefinite" calcMode="paced" path="{path_d}"/>'
                f"</circle>"
            )

    parts.append(
        f'<g>'
        f'<animateMotion dur="{dur}" begin="{begin}" repeatCount="indefinite" calcMode="paced" path="{path_d}"/>'
        f'<path d="M 0 0 L 0 17 L 4.5 13.2 L 8.2 20 L 10.6 18.8 L 7.0 12.0 L 12.8 11.6 Z" '
        f'fill="{color}" stroke="#04050D" stroke-width="1.3" stroke-linejoin="round"/>'
        f'<rect x="11" y="13" width="{pill_w}" height="20" rx="10" fill="#070A18" fill-opacity="0.92" stroke="{color}" stroke-width="1.1"/>'
        f'<text x="{11 + pill_w / 2:.1f}" y="26.5" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="#EEF2FF">{esc(label)}</text>'
        f"</g>"
    )
    return "\n  ".join(parts)


def render_hud_header(data: dict[str, Any]) -> str:
    """Render the upgraded Cyber-Luxury JARVIS // AYAAN.SYS command header SVG."""
    repo_count = data["public_repos"]
    live_count = data["live_apps_count"]
    code_mb = f"{data['total_bytes'] / (1024 * 1024):.1f} MB"

    particles = [
        (130, 82, 2.2, "#00D4FF", "6s"),
        (310, 48, 1.8, "#A855F7", "8s"),
        (520, 96, 2.0, "#FF2D78", "7s"),
        (710, 52, 2.5, "#00D4FF", "9s"),
        (860, 128, 1.8, "#FFB700", "6.5s"),
        (240, 290, 2.0, "#A855F7", "7.5s"),
        (680, 310, 2.2, "#00D4FF", "8.5s"),
        (890, 295, 1.7, "#FF2D78", "6s"),
    ]
    particles_svg = "".join(
        f'<circle cx="{px}" cy="{py}" r="{pr}" fill="{pc}" opacity="0.55">'
        f'<animate attributeName="cy" values="{py};{py-14};{py}" dur="{pd}" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0.2;0.85;0.2" dur="{pd}" repeatCount="indefinite"/>'
        f"</circle>"
        for px, py, pr, pc, pd in particles
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 360" width="1200" height="360" fill="none">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#03040A"/>
      <stop offset="52%" stop-color="#080B1A"/>
      <stop offset="100%" stop-color="#0E1228"/>
    </linearGradient>
    <linearGradient id="neonMain" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#A855F7"/>
      <stop offset="50%" stop-color="#00D4FF"/>
      <stop offset="100%" stop-color="#FF2D78"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="40%" stop-color="#C084FC"/>
      <stop offset="78%" stop-color="#00D4FF"/>
      <stop offset="100%" stop-color="#38BDF8"/>
    </linearGradient>
    <linearGradient id="borderGlow" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0.85"/>
      <stop offset="50%" stop-color="#00D4FF" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="#FF2D78" stop-opacity="0.75"/>
    </linearGradient>
    <radialGradient id="orbViolet" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#7C3AED" stop-opacity="0.36"/>
      <stop offset="100%" stop-color="#7C3AED" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="orbCyan" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#00D4FF" stop-opacity="0.26"/>
      <stop offset="100%" stop-color="#00D4FF" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="orbPink" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#FF2D78" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#FF2D78" stop-opacity="0"/>
    </radialGradient>
    <pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse">
      <path d="M 36 0 L 0 0 0 36" fill="none" stroke="#7C3AED" stroke-opacity="0.09" stroke-width="1"/>
    </pattern>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="4.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <clipPath id="cardClip">
      <rect x="2" y="2" width="1196" height="356" rx="24"/>
    </clipPath>
    <clipPath id="typeClip1">
      <rect x="64" y="248" width="0" height="22">
        <animate attributeName="width" values="0;660;660" keyTimes="0;0.45;1" dur="5s" repeatCount="indefinite"/>
      </rect>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
    .pulse {{ animation: pulseAnim 2s ease-in-out infinite; }}
    .blink {{ animation: blinkAnim 1s step-end infinite; }}
    .scan {{ animation: scanAnim 6s linear infinite; }}
    @keyframes pulseAnim {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}
    @keyframes blinkAnim {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0; }} }}
    @keyframes scanAnim {{ 0% {{ transform: translateY(-20px); opacity: 0; }} 12% {{ opacity: 0.55; }} 88% {{ opacity: 0.55; }} 100% {{ transform: translateY(370px); opacity: 0; }} }}
  </style>

  <!-- Canvas, Ambient Orbs, Particles & Scanline -->
  <g clip-path="url(#cardClip)">
    <rect x="2" y="2" width="1196" height="356" rx="24" fill="url(#bgGrad)"/>
    <rect x="2" y="2" width="1196" height="356" fill="url(#grid)"/>
    <circle cx="170" cy="65" r="280" fill="url(#orbViolet)"/>
    <circle cx="1010" cy="185" r="250" fill="url(#orbCyan)"/>
    <circle cx="520" cy="340" r="220" fill="url(#orbPink)"/>
    {particles_svg}
    <rect class="scan" x="0" y="0" width="1200" height="2.5" fill="url(#neonMain)" opacity="0.4"/>
  </g>

  <!-- Outer Neon Frame & Corner Reticles -->
  <rect x="2" y="2" width="1196" height="356" rx="24" stroke="url(#borderGlow)" stroke-width="1.6"/>
  <path d="M 28 2 L 68 2 M 2 28 L 2 68" stroke="#00D4FF" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 1132 2 L 1172 2 M 1198 28 L 1198 68" stroke="#A855F7" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 28 358 L 68 358 M 2 292 L 2 332" stroke="#A855F7" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M 1132 358 L 1172 358 M 1198 292 L 1198 332" stroke="#FF2D78" stroke-width="2.5" stroke-linecap="round"/>

  <!-- Top Telemetry Chips -->
  <rect x="44" y="28" width="308" height="28" rx="14" fill="#0C0F22" stroke="#7C3AED" stroke-opacity="0.45"/>
  <text x="62" y="46" class="mono" font-size="11" fill="#C084FC" letter-spacing="1.6">SYS.ID // AYAAN.KHALIFA · VNSGU</text>

  <rect x="366" y="28" width="256" height="28" rx="14" fill="#071A1B" stroke="#10B981" stroke-opacity="0.5"/>
  <circle cx="384" cy="42" r="4.5" fill="#10B981" class="pulse" filter="url(#glow)"/>
  <text x="398" y="46" class="mono" font-size="10.8" fill="#6EE7B7" letter-spacing="0.9">ONLINE · AVAILABLE FOR HIRE</text>

  <rect x="636" y="28" width="218" height="28" rx="14" fill="#0B0F24" stroke="#00D4FF" stroke-opacity="0.38"/>
  <text x="745" y="46" text-anchor="middle" class="mono" font-size="10.5" fill="#38BDF8" letter-spacing="1">{repo_count} REPOS · {live_count} LIVE · {code_mb}</text>

  <!-- Hero Identity -->
  <text x="46" y="128" class="disp" font-size="64" font-weight="800" letter-spacing="-1.8" fill="url(#titleGrad)" filter="url(#glow)">Ayaan Khalifa</text>
  <text x="48" y="168" class="disp" font-size="22" font-weight="600" fill="#EEF2FF">Full-Stack Architect &amp; <tspan fill="#00D4FF">Agentic AI Engineer</tspan></text>
  <text x="48" y="198" class="mono" font-size="13" fill="#8892B4">Crafting scalable React/PHP/Python platforms &amp; autonomous AI agents (Jarvis · EDITH) · Gujarat, IN</text>

  <!-- Live Boot Console -->
  <rect x="46" y="220" width="796" height="106" rx="14" fill="#050713" stroke="#7C3AED" stroke-opacity="0.38"/>
  <rect x="46" y="220" width="796" height="24" rx="14" fill="#0B0F23"/>
  <circle cx="66" cy="232" r="4" fill="#FF2D78"/>
  <circle cx="80" cy="232" r="4" fill="#FFB700"/>
  <circle cx="94" cy="232" r="4" fill="#10B981"/>
  <text x="114" y="236" class="mono" font-size="10" fill="#64748B">jarvis-hud — zsh — mission-control</text>

  <g clip-path="url(#typeClip1)">
    <text x="64" y="264" class="mono" font-size="13" fill="#C084FC">&gt; <tspan fill="#EEF2FF">jarvis.boot(</tspan><tspan fill="#00D4FF">"React 18 · Python · PHP · FastAPI · LLMs · Supabase"</tspan><tspan fill="#EEF2FF">)</tspan></text>
  </g>
  <text x="64" y="287" class="mono" font-size="12" fill="#6EE7B7">[✓] Neural orchestration online · {live_count} production apps live on Vercel &amp; Web</text>
  <text x="64" y="309" class="mono" font-size="12" fill="#8892B4">[→] Ready to build full-stack ecosystems &amp; intelligent automation</text>
  <rect x="524" y="297" width="8" height="14" rx="1.5" fill="#00D4FF" class="blink"/>

  <!-- Right Orbital JARVIS Neural Core -->
  <g transform="translate(1020, 178)">
    <circle cx="0" cy="0" r="122" stroke="#7C3AED" stroke-opacity="0.2" stroke-width="1"/>
    <circle cx="0" cy="0" r="108" stroke="#00D4FF" stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="18 10 4 10">
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="18s" repeatCount="indefinite"/>
    </circle>
    <circle cx="0" cy="0" r="85" stroke="#A855F7" stroke-opacity="0.65" stroke-width="2" stroke-dasharray="48 18 12 18">
      <animateTransform attributeName="transform" type="rotate" from="360 0 0" to="0 0 0" dur="12s" repeatCount="indefinite"/>
    </circle>
    <circle cx="0" cy="0" r="61" stroke="#FF2D78" stroke-opacity="0.5" stroke-width="1.5" stroke-dasharray="8 8">
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="8s" repeatCount="indefinite"/>
    </circle>

    <!-- Orbiting Satellites -->
    <g>
      <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0" dur="10s" repeatCount="indefinite"/>
      <circle cx="108" cy="0" r="5" fill="#00D4FF" filter="url(#glow)"/>
      <circle cx="-108" cy="0" r="4" fill="#FF2D78" filter="url(#glow)"/>
    </g>
    <g>
      <animateTransform attributeName="transform" type="rotate" from="180 0 0" to="-180 0 0" dur="7s" repeatCount="indefinite"/>
      <circle cx="0" cy="-85" r="4.5" fill="#FFB700" filter="url(#glow)"/>
      <circle cx="0" cy="85" r="3.5" fill="#10B981" filter="url(#glow)"/>
    </g>

    <circle cx="0" cy="0" r="42" fill="#0C0F22" stroke="url(#neonMain)" stroke-width="2.2"/>
    <text x="0" y="7" text-anchor="middle" class="mono" font-size="22" font-weight="700" fill="#EEF2FF">&lt;AK/&gt;</text>
    <text x="0" y="142" text-anchor="middle" class="mono" font-size="10" fill="#8892B4" letter-spacing="2.2">JARVIS CORE v2.6</text>
  </g>

  <!-- Autonomous Multiplayer Cursors -->
  {render_auto_cursor(
      "Jarvis · AI",
      "#00D4FF",
      "M 210 118 C 360 72, 540 165, 680 255 C 790 315, 920 230, 960 155 C 900 75, 520 55, 210 118 Z",
      "11s",
      ripples=[(210, 118, "0s"), (680, 255, "3.7s")],
  )}
  {render_auto_cursor(
      "React · UI",
      "#A855F7",
      "M 490 42 C 660 40, 740 120, 560 175 C 380 230, 150 285, 115 245 C 160 155, 340 46, 490 42 Z",
      "13s",
      begin="0.6s",
      ripples=[(490, 42, "0.6s"), (115, 245, "6.5s")],
  )}
  {render_auto_cursor(
      "EDITH · Ops",
      "#FF2D78",
      "M 1020 74 C 1135 120, 1120 270, 995 290 C 865 275, 750 185, 815 110 C 880 55, 950 52, 1020 74 Z",
      "10s",
      begin="1.2s",
      ripples=[(1020, 74, "1.2s")],
  )}
</svg>
"""


def render_telemetry_bento(data: dict[str, Any]) -> str:
    """Render 3-panel Live Telemetry, Language DNA, and Ship Log Bento SVG."""
    kpis = [
        ("PUBLIC REPOS", str(data["public_repos"]), "GitHub Cloud", "#A855F7", 0.88),
        ("LIVE DEPLOYED", f"{data['live_apps_count']}+", "Vercel & Web", "#00D4FF", 0.84),
        (data["metric_label"], data["metric_value"], "Verified Data", "#FFB700", 0.80),
        ("INTERNSHIP", "120h", "Thats End Tech", "#FF2D78", 0.94),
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
            f'<rect x="{kx}" y="{ky}" width="144" height="128" rx="14" fill="#0B0E20" stroke="{color}" stroke-opacity="0.32"/>'
            f'<text x="{kx+14}" y="{ky+24}" class="mono" font-size="9.5" fill="#8892B4" letter-spacing="1.2">{esc(label)}</text>'
            f'<circle cx="{kx+116}" cy="{ky+68}" r="{r}" stroke="#1E2342" stroke-width="4"/>'
            f'<circle cx="{kx+116}" cy="{ky+68}" r="{r}" stroke="{color}" stroke-width="4" stroke-linecap="round" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 {kx+116} {ky+68})"/>'
            f'<text x="{kx+14}" y="{ky+76}" class="disp" font-size="22" font-weight="800" fill="#EEF2FF">{esc(val)}</text>'
            f'<text x="{kx+14}" y="{ky+110}" class="mono" font-size="10" fill="{color}">{esc(sub)}</text>'
        )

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
            f'<rect x="816" y="{ry}" width="360" height="46" rx="11" fill="#0B0E20" stroke="#7C3AED" stroke-opacity="0.24"/>'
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
      <stop offset="100%" stop-color="#0B0F22"/>
    </linearGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
  </style>

  <rect x="2" y="2" width="350" height="386" rx="20" fill="url(#panelBg)" stroke="#7C3AED" stroke-opacity="0.38" stroke-width="1.5"/>
  <rect x="24" y="22" width="8" height="8" rx="2" fill="#A855F7"/>
  <text x="40" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">SYSTEM TELEMETRY</text>
  <text x="24" y="49" class="mono" font-size="10.5" fill="#64748B">REAL-TIME GITHUB SNAPSHOT</text>
  {''.join(kpi_svg)}

  <rect x="372" y="2" width="408" height="386" rx="20" fill="url(#panelBg)" stroke="#00D4FF" stroke-opacity="0.35" stroke-width="1.5"/>
  <rect x="398" y="22" width="8" height="8" rx="2" fill="#00D4FF"/>
  <text x="414" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">LANGUAGE DNA MATRIX</text>
  <text x="398" y="49" class="mono" font-size="10.5" fill="#64748B">BYTE-WEIGHTED ACROSS ALL PUBLIC REPOS</text>
  {''.join(lang_svg)}

  <rect x="798" y="2" width="400" height="386" rx="20" fill="url(#panelBg)" stroke="#FF2D78" stroke-opacity="0.35" stroke-width="1.5"/>
  <rect x="820" y="22" width="8" height="8" rx="2" fill="#FF2D78"/>
  <text x="836" y="30" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">RECENT SHIP LOG</text>
  <text x="820" y="49" class="mono" font-size="10.5" fill="#64748B">LATEST PUSHES &amp; LIVE DEPLOYMENTS</text>
  {''.join(ship_svg)}
</svg>
"""


def render_project_card(
    filename: str,
    tag: str,
    title: str,
    line1: str,
    line2: str,
    stack: list[str],
    accent: str,
    accent2: str,
    graphic_svg: str,
) -> str:
    """Render an individual clickable Luxury Neon Dark Bento project card SVG (388x212)."""
    pills = []
    px = 22
    for tech in stack:
        pw = max(56, len(tech) * 7.2 + 18)
        pills.append(
            f'<rect x="{px}" y="164" width="{pw:.0f}" height="24" rx="12" fill="#0E132B" stroke="{accent}" stroke-opacity="0.35"/>'
            f'<text x="{px + pw/2:.1f}" y="179.5" text-anchor="middle" class="mono" font-size="10" fill="#CBD5E1">{esc(tech)}</text>'
        )
        px += int(pw) + 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 388 212" width="388" height="212" fill="none">
  <defs>
    <linearGradient id="cbg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050712"/>
      <stop offset="100%" stop-color="#0C1024"/>
    </linearGradient>
    <linearGradient id="cborder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="{accent2}" stop-opacity="0.35"/>
    </linearGradient>
    <radialGradient id="cglow" cx="85%" cy="15%" r="60%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
    .lpulse {{ animation: lp 2s ease-in-out infinite; }}
    @keyframes lp {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}
  </style>

  <rect x="1.5" y="1.5" width="385" height="209" rx="18" fill="url(#cbg)" stroke="url(#cborder)" stroke-width="1.5"/>
  <rect x="1.5" y="1.5" width="385" height="209" rx="18" fill="url(#cglow)"/>

  <rect x="22" y="20" width="122" height="22" rx="11" fill="#091B1D" stroke="#10B981" stroke-opacity="0.45"/>
  <circle cx="35" cy="31" r="3.5" fill="#10B981" class="lpulse"/>
  <text x="45" y="34.5" class="mono" font-size="9.5" font-weight="700" fill="#6EE7B7">{esc(tag)}</text>

  <g transform="translate(278, 16)">
    {graphic_svg}
  </g>

  <text x="22" y="76" class="disp" font-size="22" font-weight="800" fill="#F8FAFC">{esc(title)}</text>
  <text x="22" y="104" class="disp" font-size="12.8" fill="#94A3B8">{esc(line1)}</text>
  <text x="22" y="123" class="disp" font-size="12.8" fill="#94A3B8">{esc(line2)}</text>

  <line x1="22" y1="146" x2="366" y2="146" stroke="{accent}" stroke-opacity="0.16"/>

  {''.join(pills)}
  <text x="366" y="180" text-anchor="end" class="mono" font-size="10.5" font-weight="700" fill="{accent}">OPEN ↗</text>

  <!-- Subtle Auto-Pointer Hovering Launch Button -->
  <circle cx="348" cy="176" r="2" stroke="{accent}" stroke-width="1.4" fill="none" opacity="0">
    <animate attributeName="r" values="2;16" dur="1.2s" begin="2.4s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.85;0" dur="1.2s" begin="2.4s" repeatCount="indefinite"/>
  </circle>
  <g>
    <animateMotion dur="7s" repeatCount="indefinite" calcMode="paced" path="M 210 92 C 275 115, 330 148, 348 176 C 320 192, 180 145, 210 92 Z"/>
    <path d="M 0 0 L 0 13 L 3.5 10 L 6.3 15.2 L 8.2 14.3 L 5.4 9.2 L 9.8 8.9 Z" fill="{accent}" stroke="#04050D" stroke-width="1.1"/>
  </g>
</svg>
"""


def generate_project_cards() -> None:
    """Create the 6 bespoke clickable project card SVGs."""
    cards = [
        (
            "card-heyo.svg",
            "SOCIAL · LIVE",
            "HEYO Platform",
            "Privacy-first social introduction app —",
            '"Say hello, naturally."',
            ["React 18", "Framer", "Supabase"],
            "#00D4FF",
            "#7C3AED",
            '<rect x="0" y="6" width="84" height="44" rx="10" fill="#0B1126" stroke="#00D4FF" stroke-opacity="0.35"/>'
            '<circle cx="22" cy="28" r="10" fill="#7C3AED" opacity="0.7"/>'
            '<circle cx="42" cy="28" r="10" fill="#00D4FF" opacity="0.65"><animate attributeName="cx" values="42;48;42" dur="3s" repeatCount="indefinite"/></circle>'
            '<circle cx="64" cy="28" r="4" fill="#10B981"/>',
        ),
        (
            "card-jarvis.svg",
            "AI AGENT · LIVE",
            "Jarvis AI Core",
            "Autonomous assistant with voice ops,",
            "RAG pipelines & smart tool execution.",
            ["Python", "FastAPI", "LLMs"],
            "#A855F7",
            "#FF2D78",
            '<circle cx="46" cy="28" r="20" stroke="#A855F7" stroke-opacity="0.4" stroke-dasharray="10 6"><animateTransform attributeName="transform" type="rotate" from="0 46 28" to="360 46 28" dur="8s" repeatCount="indefinite"/></circle>'
            '<circle cx="46" cy="28" r="11" stroke="#00D4FF" stroke-width="2"><animate attributeName="r" values="9;13;9" dur="2.2s" repeatCount="indefinite"/></circle>'
            '<circle cx="46" cy="28" r="4" fill="#FF2D78"/>',
        ),
        (
            "card-ha.svg",
            "FULL-STACK · LIVE",
            "Habibi Airways",
            "Airline booking ecosystem with real-time",
            "seat maps, fare matrix & Firebase auth.",
            ["React", "Firebase", "Node.js"],
            "#38BDF8",
            "#A855F7",
            '<path d="M 6 42 Q 46 4 86 36" stroke="#38BDF8" stroke-width="2" stroke-dasharray="4 4"/>'
            '<circle r="4.5" fill="#FFB700"><animateMotion dur="2.8s" repeatCount="indefinite" path="M 6 42 Q 46 4 86 36"/></circle>'
            '<circle cx="6" cy="42" r="3" fill="#38BDF8"/><circle cx="86" cy="36" r="3" fill="#A855F7"/>',
        ),
        (
            "card-hotel.svg",
            "HOSPITALITY · LIVE",
            "Royale Vista HMS",
            "Hotel management suite with automated",
            "bookings, room availability & analytics.",
            ["PHP", "React", "MySQL"],
            "#FFB700",
            "#FF2D78",
            '<rect x="14" y="30" width="12" height="18" rx="3" fill="#FFB700" opacity="0.65"/>'
            '<rect x="32" y="18" width="12" height="30" rx="3" fill="#A855F7" opacity="0.85"><animate attributeName="height" values="22;32;22" dur="2.6s" repeatCount="indefinite"/><animate attributeName="y" values="26;16;26" dur="2.6s" repeatCount="indefinite"/></rect>'
            '<rect x="50" y="10" width="12" height="38" rx="3" fill="#00D4FF" opacity="0.85"/>'
            '<rect x="68" y="24" width="12" height="24" rx="3" fill="#FF2D78" opacity="0.75"/>',
        ),
        (
            "card-workflow.svg",
            "CROSS-PLAT · LIVE",
            "WorkFlow Pro",
            "Web & Capacitor Android analytics hub",
            "with interactive charts & XLSX export.",
            ["React", "Capacitor", "Recharts"],
            "#10B981",
            "#00D4FF",
            '<polyline points="8,42 26,28 44,34 62,14 82,20" stroke="#10B981" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
            '<circle cx="62" cy="14" r="4" fill="#00D4FF"/>',
        ),
        (
            "card-spend.svg",
            "FINTECH · LIVE",
            "Spend Tracker",
            "Personal finance & expense tracker with",
            "real-time Recharts & Firebase sync.",
            ["React", "Recharts", "Firebase"],
            "#FF2D78",
            "#FFB700",
            '<circle cx="48" cy="28" r="18" stroke="#1E2342" stroke-width="6"/>'
            '<circle cx="48" cy="28" r="18" stroke="#FF2D78" stroke-width="6" stroke-dasharray="68 113" stroke-linecap="round" transform="rotate(-90 48 28)"/>'
            '<circle cx="48" cy="28" r="18" stroke="#FFB700" stroke-width="6" stroke-dasharray="28 113" stroke-dashoffset="-74" stroke-linecap="round" transform="rotate(-90 48 28)"/>',
        ),
    ]
    for args in cards:
        filename = args[0]
        (ASSETS_DIR / filename).write_text(render_project_card(*args), encoding="utf-8")


def render_architecture_matrix() -> str:
    """Render the Agentic AI Core, Full-Stack Ecosystem, and Skill Radar Bento SVG."""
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

  <rect x="2" y="2" width="384" height="316" rx="20" fill="url(#cardBg)" stroke="#A855F7" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="26" y="34" class="mono" font-size="12" font-weight="700" fill="#C084FC" letter-spacing="1.6">01 // AGENTIC AI PIPELINE</text>
  <text x="26" y="54" class="mono" font-size="10.5" fill="#64748B">JARVIS &amp; EDITH MULTI-AGENT ARCHITECTURE</text>

  <path id="aiFlow1" d="M 94 114 C 145 114, 145 154, 194 154" stroke="url(#flowGrad)" stroke-width="2" stroke-opacity="0.55"/>
  <path id="aiFlow2" d="M 94 196 C 145 196, 145 154, 194 154" stroke="#FF2D78" stroke-width="2" stroke-opacity="0.45"/>
  <path id="aiFlow3" d="M 274 154 L 320 154" stroke="#00D4FF" stroke-width="2" stroke-opacity="0.65"/>

  <circle r="4" fill="#00D4FF"><animateMotion dur="2.2s" repeatCount="indefinite" path="M 94 114 C 145 114, 145 154, 194 154"/></circle>
  <circle r="4" fill="#FF2D78"><animateMotion dur="2.6s" repeatCount="indefinite" path="M 94 196 C 145 196, 145 154, 194 154"/></circle>
  <circle r="4" fill="#10B981"><animateMotion dur="1.6s" repeatCount="indefinite" path="M 274 154 L 320 154"/></circle>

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

  <rect x="810" y="2" width="388" height="316" rx="20" fill="url(#cardBg)" stroke="#FF2D78" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="834" y="34" class="mono" font-size="12" font-weight="700" fill="#FB7185" letter-spacing="1.6">03 // CAPABILITY RADAR</text>
  <text x="834" y="54" class="mono" font-size="10.5" fill="#64748B">CORE ENGINEERING PROFICIENCY</text>

  {''.join(grid_polys)}
  {''.join(axis_lines)}
  <line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - max_r}" stroke="#00D4FF" stroke-width="2" stroke-opacity="0.65">
    <animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="6s" repeatCount="indefinite"/>
  </line>
  <polygon points="{' '.join(data_pts)}" fill="url(#radarFill)" stroke="#00D4FF" stroke-width="2"/>
  {''.join(dot_nodes)}
  {''.join(labels)}

  <!-- Autonomous Agent Cursors -->
  {render_auto_cursor(
      "Agent-01",
      "#00D4FF",
      "M 64 114 C 140 120, 220 155, 340 154 C 460 150, 560 112, 470 112 C 330 112, 160 185, 64 114 Z",
      "10s",
      ripples=[(232, 154, "2.5s"), (470, 112, "6s")],
  )}
  {render_auto_cursor(
      "Builder",
      "#FFB700",
      "M 640 200 C 780 240, 940 245, 1000 100 C 1075 155, 960 250, 740 265 C 620 265, 560 215, 640 200 Z",
      "12s",
      begin="0.8s",
      ripples=[(1000, 100, "4.5s")],
  )}
</svg>
"""


def render_mission_timeline() -> str:
    """Render an animated 4-node Engineering Journey & Education timeline SVG."""
    milestones = [
        ("2023 — 2026", "BCA · VNSGU Surat", "CS Core · DBMS · OS · Web", "#A855F7", 155),
        ("AUG 2025 — 2026", "Full-Stack Builder", "HEYO · Habibi Airways · HMS", "#00D4FF", 450),
        ("OCT — NOV 2025", "Thats End Tech (120h)", "React UI · REST · Firebase", "#FFB700", 745),
        ("MAR 2026 — NOW", "Prompt & AI Engineer", "Jarvis · EDITH · RAG · FastAPI", "#FF2D78", 1040),
    ]

    nodes_svg = []
    for period, title, sub, color, mx in milestones:
        nodes_svg.append(
            f'<rect x="{mx-125}" y="106" width="250" height="92" rx="14" fill="#0B0E20" stroke="{color}" stroke-opacity="0.38"/>'
            f'<circle cx="{mx}" cy="84" r="9" fill="#04050D" stroke="{color}" stroke-width="2.5"/>'
            f'<circle cx="{mx}" cy="84" r="4" fill="{color}"/>'
            f'<line x1="{mx}" y1="93" x2="{mx}" y2="106" stroke="{color}" stroke-opacity="0.5" stroke-width="1.5"/>'
            f'<text x="{mx}" y="130" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="{color}" letter-spacing="1.2">{esc(period)}</text>'
            f'<text x="{mx}" y="155" text-anchor="middle" class="disp" font-size="15.5" font-weight="700" fill="#EEF2FF">{esc(title)}</text>'
            f'<text x="{mx}" y="179" text-anchor="middle" class="mono" font-size="10.5" fill="#8892B4">{esc(sub)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 222" width="1200" height="222" fill="none">
  <defs>
    <linearGradient id="tlBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050712"/>
      <stop offset="100%" stop-color="#0A0E21"/>
    </linearGradient>
    <linearGradient id="tlLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#A855F7"/>
      <stop offset="35%" stop-color="#00D4FF"/>
      <stop offset="70%" stop-color="#FFB700"/>
      <stop offset="100%" stop-color="#FF2D78"/>
    </linearGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
  </style>

  <rect x="2" y="2" width="1196" height="218" rx="20" fill="url(#tlBg)" stroke="#7C3AED" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="28" y="34" class="mono" font-size="12" font-weight="700" fill="#EEF2FF" letter-spacing="1.8">MISSION TIMELINE // JOURNEY &amp; CREDENTIALS</text>
  <text x="1172" y="34" text-anchor="end" class="mono" font-size="10.5" fill="#C084FC">NAVSARI, GUJARAT · OPEN TO REMOTE</text>

  <path id="track" d="M 155 84 L 1040 84" stroke="url(#tlLine)" stroke-width="2.5" stroke-opacity="0.5"/>
  <circle r="5" fill="#FFFFFF">
    <animateMotion dur="4.5s" repeatCount="indefinite" path="M 155 84 L 1040 84"/>
  </circle>

  {''.join(nodes_svg)}

  {render_auto_cursor(
      "Ayaan.dev",
      "#00D4FF",
      "M 155 152 C 300 125, 360 165, 450 152 C 600 125, 660 165, 745 152 C 890 125, 960 165, 1040 152 C 880 198, 420 198, 155 152 Z",
      "12s",
      ripples=[(155, 152, "0s"), (450, 152, "3s"), (745, 152, "6s"), (1040, 152, "9s")],
  )}
</svg>
"""


def render_page_builder_sim(data: dict[str, Any]) -> str:
    """Render an animated 10s multi-cursor page-building studio simulation SVG."""
    repo_count = data["public_repos"]
    live_count = data["live_apps_count"]

    def cursor_sprite(label: str, color: str, values: str, key_times: str) -> str:
        pw = max(66, int(len(label) * 6.8 + 18))
        return (
            f'<g>'
            f'<animateTransform attributeName="transform" type="translate" dur="10s" repeatCount="indefinite" '
            f'calcMode="linear" values="{values}" keyTimes="{key_times}"/>'
            f'<path d="M 0 0 L 0 18 L 4.8 14 L 8.6 21 L 11.2 19.7 L 7.4 12.6 L 13.5 12.2 Z" '
            f'fill="{color}" stroke="#04050D" stroke-width="1.4" stroke-linejoin="round"/>'
            f'<rect x="12" y="14" width="{pw}" height="21" rx="10.5" fill="#070A18" fill-opacity="0.95" stroke="{color}" stroke-width="1.2"/>'
            f'<text x="{12 + pw / 2:.1f}" y="28" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="#EEF2FF">{esc(label)}</text>'
            f'</g>'
        )

    # Synchronized 10s build loop:
    # 0.00-0.25: UI Bot drags Navbar (228,84 -> 1152,136)
    # 0.16-0.50: Ayaan Dev builds Hero Card + types title + clicks CTA
    # 0.36-0.72: Jarvis AI builds Analytics & Code Bento + animated bars
    # 0.72-0.90: All 3 converge & deploy live! 0.90-1.00: reset
    c_ui = cursor_sprite(
        "UI · Bot",
        "#A855F7",
        "108,116; 228,84; 1152,136; 1152,136; 960,110; 1085,110; 1085,110; 108,116",
        "0; 0.08; 0.22; 0.32; 0.60; 0.76; 0.90; 1",
    )
    c_dev = cursor_sprite(
        "Ayaan · Dev",
        "#00D4FF",
        "108,166; 108,166; 228,156; 698,374; 320,232; 300,336; 1060,118; 1060,118; 108,166",
        "0; 0.14; 0.22; 0.34; 0.42; 0.50; 0.74; 0.90; 1",
    )
    c_ai = cursor_sprite(
        "Jarvis · AI",
        "#FF2D78",
        "108,266; 108,266; 718,156; 1152,374; 845,255; 1045,235; 1105,114; 1105,114; 108,266",
        "0; 0.32; 0.42; 0.54; 0.62; 0.70; 0.78; 0.90; 1",
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 420" width="1200" height="420" fill="none">
  <defs>
    <linearGradient id="pbBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#04050D"/>
      <stop offset="100%" stop-color="#0A0E22"/>
    </linearGradient>
    <linearGradient id="pbAccent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED"/>
      <stop offset="50%" stop-color="#00D4FF"/>
      <stop offset="100%" stop-color="#FF2D78"/>
    </linearGradient>
    <linearGradient id="pbCta" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#7C3AED"/>
      <stop offset="100%" stop-color="#00D4FF"/>
    </linearGradient>
    <pattern id="dotGrid" width="20" height="20" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="#7C3AED" fill-opacity="0.22"/>
    </pattern>
    <clipPath id="heroTypeClip">
      <rect x="252" y="198" width="0" height="64">
        <animate attributeName="width" dur="10s" repeatCount="indefinite"
          values="0; 0; 420; 420; 0" keyTimes="0; 0.34; 0.46; 0.92; 1"/>
      </rect>
    </clipPath>
    <filter id="pbGlow" x="-15%" y="-15%" width="130%" height="130%">
      <feGaussianBlur stdDeviation="3.5" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace; }}
    .disp {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }}
  </style>

  <!-- Studio Outer Frame -->
  <rect x="2" y="2" width="1196" height="416" rx="22" fill="url(#pbBg)" stroke="#7C3AED" stroke-opacity="0.45" stroke-width="1.5"/>
  <rect x="204" y="64" width="972" height="332" rx="14" fill="#060916"/>
  <rect x="204" y="64" width="972" height="332" rx="14" fill="url(#dotGrid)"/>

  <!-- Top IDE/Figma Studio Toolbar -->
  <path d="M 2 24 Q 2 2 24 2 L 1176 2 Q 1198 2 1198 24 L 1198 48 L 2 48 Z" fill="#0B0F23"/>
  <line x1="2" y1="48" x2="1198" y2="48" stroke="#7C3AED" stroke-opacity="0.28"/>
  <circle cx="28" cy="25" r="5.5" fill="#FF2D78"/>
  <circle cx="48" cy="25" r="5.5" fill="#FFB700"/>
  <circle cx="68" cy="25" r="5.5" fill="#10B981"/>
  <text x="94" y="29" class="mono" font-size="11.5" font-weight="700" fill="#EEF2FF">ayaan-studio.tsx — LIVE MULTI-CURSOR PAGE BUILDER</text>

  <rect x="850" y="13" width="144" height="24" rx="12" fill="#131836" stroke="#A855F7" stroke-opacity="0.45"/>
  <text x="922" y="28.5" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="#C084FC">3 CURSORS ACTIVE</text>

  <rect x="1006" y="13" width="168" height="24" rx="12" fill="#071E1B" stroke="#10B981" stroke-opacity="0.5"/>
  <circle cx="1021" cy="25" r="3.5" fill="#10B981">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.4s" repeatCount="indefinite"/>
  </circle>
  <text x="1095" y="28.5" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="#6EE7B7">AUTO-BUILD · LIVE</text>

  <!-- Left Component Layers Palette -->
  <rect x="20" y="64" width="168" height="332" rx="14" fill="#080B1A" stroke="#7C3AED" stroke-opacity="0.25"/>
  <text x="36" y="90" class="mono" font-size="10.5" font-weight="700" fill="#8892B4" letter-spacing="1.4">COMPONENTS</text>

  <rect x="32" y="104" width="144" height="34" rx="9" fill="#0F1430" stroke="#A855F7" stroke-opacity="0.45"/>
  <text x="46" y="125" class="mono" font-size="10.5" fill="#C084FC">&lt;Navbar /&gt;</text>

  <rect x="32" y="150" width="144" height="34" rx="9" fill="#0F1430" stroke="#00D4FF" stroke-opacity="0.45"/>
  <text x="46" y="171" class="mono" font-size="10.5" fill="#38BDF8">&lt;HeroBlock /&gt;</text>

  <rect x="32" y="196" width="144" height="34" rx="9" fill="#0F1430" stroke="#7C3AED" stroke-opacity="0.35"/>
  <text x="46" y="217" class="mono" font-size="10.5" fill="#EEF2FF">&lt;DeployCTA /&gt;</text>

  <rect x="32" y="242" width="144" height="34" rx="9" fill="#0F1430" stroke="#FF2D78" stroke-opacity="0.45"/>
  <text x="46" y="263" class="mono" font-size="10.5" fill="#FB7185">&lt;LiveChart /&gt;</text>

  <rect x="32" y="288" width="144" height="34" rx="9" fill="#0F1430" stroke="#FFB700" stroke-opacity="0.4"/>
  <text x="46" y="309" class="mono" font-size="10.5" fill="#FCD34D">&lt;ShipBadge /&gt;</text>

  <text x="36" y="356" class="mono" font-size="9.5" fill="#64748B">STATUS</text>
  <text x="36" y="375" class="mono" font-size="10.5" font-weight="700" fill="#10B981">
    Building UI...
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="1;1;0;0;1" keyTimes="0;0.74;0.75;0.94;1"/>
  </text>
  <text x="36" y="375" class="mono" font-size="10.5" font-weight="700" fill="#00D4FF" opacity="0">
    ✓ Shipped Live!
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.74;0.76;0.93;1"/>
  </text>

  <!-- Canvas Blueprint Wireframe Guides -->
  <rect x="228" y="84" width="924" height="52" rx="12" stroke="#1E2547" stroke-dasharray="6 5"/>
  <rect x="228" y="156" width="470" height="218" rx="14" stroke="#1E2547" stroke-dasharray="6 5"/>
  <rect x="718" y="156" width="434" height="218" rx="14" stroke="#1E2547" stroke-dasharray="6 5"/>

  <!-- STEP 1: Navbar Being Drawn & Snapped by UI Bot -->
  <rect x="228" y="84" width="0" height="52" rx="12" fill="#0D1229" stroke="#A855F7" stroke-width="1.5" stroke-dasharray="5 4" opacity="0">
    <animate attributeName="width" dur="10s" repeatCount="indefinite" values="0;0;924;924;0" keyTimes="0;0.08;0.22;0.94;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;1;1;0;0" keyTimes="0;0.08;0.24;0.26;1"/>
  </rect>
  <g opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.20;0.25;0.92;1"/>
    <rect x="228" y="84" width="924" height="52" rx="12" fill="#0C1026" stroke="#A855F7" stroke-opacity="0.5"/>
    <circle cx="254" cy="110" r="8" fill="url(#pbCta)"/>
    <text x="272" y="114" class="disp" font-size="14" font-weight="800" fill="#EEF2FF">AYAAN.SYS</text>
    <text x="580" y="114" class="mono" font-size="11" fill="#94A3B8">Home  ·  Projects  ·  Agentic AI  ·  Stack</text>
    <rect x="1028" y="96" width="106" height="28" rx="14" fill="url(#pbCta)"/>
    <text x="1081" y="114" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="#FFFFFF">DEPLOY ↗</text>
  </g>

  <!-- STEP 2: Hero Card Drawn & Typed by Ayaan Dev -->
  <rect x="228" y="156" width="0" height="0" rx="14" fill="#0B1126" stroke="#00D4FF" stroke-width="1.5" stroke-dasharray="5 4" opacity="0">
    <animate attributeName="width" dur="10s" repeatCount="indefinite" values="0;0;470;470;0" keyTimes="0;0.22;0.34;0.94;1"/>
    <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;218;218;0" keyTimes="0;0.22;0.34;0.94;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;1;1;0;0" keyTimes="0;0.22;0.35;0.38;1"/>
  </rect>
  <g opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.32;0.36;0.92;1"/>
    <rect x="228" y="156" width="470" height="218" rx="14" fill="#0B0F23" stroke="#00D4FF" stroke-opacity="0.45"/>
    <rect x="252" y="174" width="154" height="20" rx="10" fill="#071E1B" stroke="#10B981" stroke-opacity="0.5"/>
    <text x="329" y="187.5" text-anchor="middle" class="mono" font-size="9" font-weight="700" fill="#6EE7B7">FULL-STACK &amp; AI ENGINEER</text>
  </g>
  <g clip-path="url(#heroTypeClip)">
    <text x="252" y="226" class="disp" font-size="24" font-weight="800" fill="#FFFFFF">Building Scalable AI</text>
    <text x="252" y="254" class="disp" font-size="24" font-weight="800" fill="#00D4FF">&amp; Web Ecosystems</text>
  </g>
  <g opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.45;0.50;0.92;1"/>
    <text x="252" y="286" class="mono" font-size="11" fill="#8892B4">React 18 · Python · PHP · FastAPI · {repo_count} Repos</text>
    <rect x="252" y="312" width="166" height="38" rx="19" fill="url(#pbCta)" filter="url(#pbGlow)"/>
    <text x="335" y="335" text-anchor="middle" class="mono" font-size="11" font-weight="700" fill="#FFFFFF">LAUNCH JARVIS ↗</text>
    <rect x="432" y="312" width="136" height="38" rx="19" fill="#0D1229" stroke="#7C3AED" stroke-opacity="0.6"/>
    <text x="500" y="335" text-anchor="middle" class="mono" font-size="11" font-weight="700" fill="#C084FC">{live_count}+ LIVE APPS</text>
  </g>

  <!-- STEP 3: Analytics & Code Card Built by Jarvis AI -->
  <rect x="718" y="156" width="0" height="0" rx="14" fill="#0B1126" stroke="#FF2D78" stroke-width="1.5" stroke-dasharray="5 4" opacity="0">
    <animate attributeName="width" dur="10s" repeatCount="indefinite" values="0;0;434;434;0" keyTimes="0;0.42;0.54;0.94;1"/>
    <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;218;218;0" keyTimes="0;0.42;0.54;0.94;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;1;1;0;0" keyTimes="0;0.42;0.55;0.58;1"/>
  </rect>
  <g opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.52;0.56;0.92;1"/>
    <rect x="718" y="156" width="434" height="218" rx="14" fill="#0B0F23" stroke="#FF2D78" stroke-opacity="0.45"/>
    <text x="742" y="184" class="mono" font-size="10.5" font-weight="700" fill="#FB7185">LIVE TELEMETRY PREVIEW</text>
    <text x="1128" y="184" text-anchor="end" class="mono" font-size="10" fill="#00D4FF">99.9% UPTIME</text>

    <!-- Animated Chart Bars -->
    <rect x="746" y="314" width="32" height="0" rx="6" fill="#7C3AED">
      <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;58;58;0" keyTimes="0;0.56;0.64;0.92;1"/>
      <animate attributeName="y" dur="10s" repeatCount="indefinite" values="314;314;256;256;314" keyTimes="0;0.56;0.64;0.92;1"/>
    </rect>
    <rect x="790" y="314" width="32" height="0" rx="6" fill="#A855F7">
      <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;86;86;0" keyTimes="0;0.58;0.66;0.92;1"/>
      <animate attributeName="y" dur="10s" repeatCount="indefinite" values="314;314;228;228;314" keyTimes="0;0.58;0.66;0.92;1"/>
    </rect>
    <rect x="834" y="314" width="32" height="0" rx="6" fill="#00D4FF">
      <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;106;106;0" keyTimes="0;0.60;0.68;0.92;1"/>
      <animate attributeName="y" dur="10s" repeatCount="indefinite" values="314;314;208;208;314" keyTimes="0;0.60;0.68;0.92;1"/>
    </rect>
    <rect x="878" y="314" width="32" height="0" rx="6" fill="#FF2D78">
      <animate attributeName="height" dur="10s" repeatCount="indefinite" values="0;0;74;74;0" keyTimes="0;0.62;0.70;0.92;1"/>
      <animate attributeName="y" dur="10s" repeatCount="indefinite" values="314;314;240;240;314" keyTimes="0;0.62;0.70;0.92;1"/>
    </rect>

    <!-- Mini Code Box -->
    <rect x="934" y="206" width="194" height="108" rx="10" fill="#060814" stroke="#7C3AED" stroke-opacity="0.35"/>
    <text x="948" y="228" class="mono" font-size="10" fill="#C084FC">const stack = &#123;</text>
    <text x="958" y="246" class="mono" font-size="10" fill="#00D4FF">ui: "React 18",</text>
    <text x="958" y="264" class="mono" font-size="10" fill="#6EE7B7">ai: "Jarvis",</text>
    <text x="958" y="282" class="mono" font-size="10" fill="#FCD34D">api: "FastAPI"</text>
    <text x="948" y="300" class="mono" font-size="10" fill="#C084FC">&#125;;</text>

    <text x="746" y="352" class="mono" font-size="10.5" fill="#94A3B8">Synced live via GitHub Actions · Zero Third-Party Lag</text>
  </g>

  <!-- STEP 4: Deploy Success Highlight Pulse -->
  <rect x="222" y="78" width="936" height="302" rx="16" stroke="#10B981" stroke-width="2" opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;0.85;0;0" keyTimes="0;0.76;0.82;0.92;1"/>
  </rect>
  <g opacity="0">
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;1;0" keyTimes="0;0.76;0.80;0.92;1"/>
    <rect x="866" y="96" width="150" height="28" rx="14" fill="#07221B" stroke="#10B981"/>
    <text x="941" y="114" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="#6EE7B7">✓ BUILT IN REAL-TIME</text>
  </g>

  <!-- Click Ripples Synced to Cursor Actions -->
  <circle cx="300" cy="336" r="2" stroke="#00D4FF" stroke-width="1.8" fill="none" opacity="0">
    <animate attributeName="r" dur="10s" repeatCount="indefinite" values="2;2;24;24" keyTimes="0;0.49;0.58;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;0.95;0;0" keyTimes="0;0.49;0.50;0.58;1"/>
  </circle>
  <circle cx="845" cy="255" r="2" stroke="#FF2D78" stroke-width="1.8" fill="none" opacity="0">
    <animate attributeName="r" dur="10s" repeatCount="indefinite" values="2;2;24;24" keyTimes="0;0.61;0.70;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;0.95;0;0" keyTimes="0;0.61;0.62;0.70;1"/>
  </circle>
  <circle cx="1081" cy="110" r="2" stroke="#10B981" stroke-width="2" fill="none" opacity="0">
    <animate attributeName="r" dur="10s" repeatCount="indefinite" values="2;2;28;28" keyTimes="0;0.75;0.86;1"/>
    <animate attributeName="opacity" dur="10s" repeatCount="indefinite" values="0;0;1;0;0" keyTimes="0;0.75;0.76;0.86;1"/>
  </circle>

  <!-- The 3 Autonomous Collaborator Cursors -->
  {c_ui}
  {c_dev}
  {c_ai}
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
    (ASSETS_DIR / "page-builder-sim.svg").write_text(render_page_builder_sim(data), encoding="utf-8")
    (ASSETS_DIR / "telemetry-bento.svg").write_text(render_telemetry_bento(data), encoding="utf-8")
    (ASSETS_DIR / "architecture-matrix.svg").write_text(render_architecture_matrix(), encoding="utf-8")
    (ASSETS_DIR / "mission-timeline.svg").write_text(render_mission_timeline(), encoding="utf-8")
    (ASSETS_DIR / "activity-wave.svg").write_text(render_activity_wave(data), encoding="utf-8")
    generate_project_cards()
    print(f"Generated 12 SVG dashboard assets for {USERNAME} at {data['generated_at']}")


if __name__ == "__main__":
    main()
