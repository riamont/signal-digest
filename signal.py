#!/usr/bin/env python3
"""Signal — one-shot game dev + AI digest generator.

Run: python signal.py [--lookback HOURS] [--source NAME] [--no-thumbs] [--no-push]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

REPO_ROOT = Path(__file__).resolve().parent
TEMPLATE_PATH = REPO_ROOT / "template.html"
OUTPUT_PATH = REPO_ROOT / "index.html"
THUMBS_DIR = REPO_ROOT / "thumbs"
ACCOUNTS_PATH = REPO_ROOT / "accounts.txt"

USER_AGENT = "SignalDigest/0.1 (riamont/signal-digest)"
HTTP_TIMEOUT = 8
MAX_ITEMS_PER_SOURCE = 12
MAX_TILES = 60

# ============================================================================
# Project profiles (edit here to retune)
# ============================================================================
PROJECTS = {
    "Bigwood": {
        "keywords": [
            "unity", "hdrp", "volumetric fog", "shader graph", "terrain",
            "environment art", "pacific northwest", "atmospheric", "horror",
            "twin peaks", "lighting", "post-processing", "metahuman",
            "trellis", "character pipeline", "blender", "fog",
        ],
        "priority_combos": [
            ("unity", "hdrp"),
            ("unity", "fog"),
            ("unity", "horror"),
            ("trellis", "character"),
            ("hdrp", "environment"),
        ],
    },
    "Game Dev": {
        "keywords": [
            "game dev", "gamedev", "godot", "indie",
            "engine", "level design", "narrative", "postmortem", "gdc",
        ],
        "priority_combos": [],
    },
}

CATEGORY_KEYWORDS = {
    "freebie": [r"\bfree\b", r"\bgiveaway\b", r"free for the month", r"\bsale\b",
                r"\bbundle\b", r"\bdiscount\b", r"\bhumble\b"],
    "engines": [r"\bunity\b", r"\bhdrp\b", r"\bblender\b",
                r"\bgodot\b", r"\bhoudini\b", r"\bsubstance\b", r"\bzbrush\b"],
    "assets": [r"\bmegascans\b", r"\bquixel\b", r"\bkitbash3d\b", r"\bnaturemanufacture\b",
               r"\bpolyhaven\b", r"\bsketchfab\b", r"\bfab\b"],
    "ai":      [r"\bllm\b", r"\bai\b", r"\bgenerative\b", r"\bcomfyui\b",
                r"\bstable diffusion\b", r"\btrellis\b", r"\bmetahuman\b",
                r"image[- ]to[- ]3d", r"\btransformers?\b", r"\bdiffusion\b",
                r"fine[- ]tuning", r"\blora\b"],
    "llm":     [r"\bllm\b", r"\bclaude\b", r"\bgpt\b", r"\bmcp\b"],
    "tutorial": [r"\btutorial\b", r"\btips\b", r"\bworkflow\b", r"\bpipeline\b",
                 r"\btechnique\b", r"\bbreakdown\b", r"\bpostmortem\b", r"\bdevlog\b"],
    "horror":  [r"\bhorror\b", r"\batmospheric\b", r"environment art", r"\blighting\b",
                r"\bshader\b", r"\bterrain\b", r"\bphotoreal\b"],
}

GITHUB_TOPICS = [
    "unity", "blender", "gamedev", "horror-game",
    "llm", "mcp", "claude", "comfyui", "3d-generation",
]

# ============================================================================
# Source registry — display name + CSS color var. Order matters.
# ============================================================================
SOURCES: list[dict] = []  # populated by @source

def source(name: str, color_var: str):
    def deco(fn: Callable):
        SOURCES.append({"name": name, "color_var": color_var, "fn": fn})
        return fn
    return deco

# ============================================================================
# Util
# ============================================================================
def log(msg: str) -> None:
    print(f"  {msg}", flush=True)

def now_ts() -> int:
    return int(time.time())

def short_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8", "ignore")).hexdigest()[:16]

def age_label(ts: int) -> str:
    delta = now_ts() - ts
    if delta < 60: return "just now"
    if delta < 3600: return f"{delta // 60}m ago"
    if delta < 86400: return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"

def http_get(url: str, headers: dict | None = None, timeout: int = HTTP_TIMEOUT):
    import requests
    h = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    if headers: h.update(headers)
    return requests.get(url, headers=h, timeout=timeout, allow_redirects=True)

def parse_rss(url: str, source_name: str, color_var: str, max_items: int = MAX_ITEMS_PER_SOURCE) -> list[dict]:
    import feedparser
    feed = feedparser.parse(url, agent=USER_AGENT, request_headers={"User-Agent": USER_AGENT})
    out = []
    for e in feed.entries[:max_items]:
        ts = None
        for k in ("published_parsed", "updated_parsed", "created_parsed"):
            v = getattr(e, k, None)
            if v:
                ts = int(time.mktime(v))
                break
        if ts is None:
            ts = now_ts()
        link = getattr(e, "link", None)
        title = getattr(e, "title", None)
        if not link or not title:
            continue
        summary = getattr(e, "summary", "") or getattr(e, "description", "")
        summary = strip_html(summary)[:280]
        out.append(make_item(
            url=link, title=clean_text(title), summary=summary,
            source=source_name, color_var=color_var, ts=ts,
        ))
    return out

def strip_html(s: str) -> str:
    if not s: return ""
    from bs4 import BeautifulSoup
    return BeautifulSoup(s, "html.parser").get_text(" ", strip=True)

def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())

def make_item(*, url: str, title: str, summary: str, source: str, color_var: str,
              ts: int, extra_meta: str | None = None) -> dict:
    return {
        "id": short_id(url),
        "url": url,
        "title": title,
        "summary": summary,
        "source": source,
        "source_color_var": color_var,
        "ts": ts,
        "extra_meta": extra_meta,
        "tags": [],
        "project": None,
        "impact": "none",
        "age_label": age_label(ts),
        "freebie_label": None,
        "thumb": None,
        "fb": 0,
    }

# ============================================================================
# Fetchers
# ============================================================================
@source("GameFromScratch", "--c-gfs")
def fetch_gfs():
    return parse_rss("https://gamefromscratch.com/feed/", "GameFromScratch", "--c-gfs")

@source("80 Level", "--c-80lv")
def fetch_80lv():
    return parse_rss("https://80.lv/feed/", "80 Level", "--c-80lv")

@source("Game Developer", "--c-gamedev")
def fetch_gamedev():
    return parse_rss("https://www.gamedeveloper.com/rss.xml", "Game Developer", "--c-gamedev")

@source("GamesIndustry.biz", "--c-gibiz")
def fetch_gibiz():
    return parse_rss("https://www.gamesindustry.biz/feed", "GamesIndustry.biz", "--c-gibiz")

@source("Polygon", "--c-polygon")
def fetch_polygon():
    return parse_rss("https://www.polygon.com/rss/index.xml", "Polygon", "--c-polygon")

@source("Rock Paper Shotgun", "--c-rps")
def fetch_rps():
    return parse_rss("https://www.rockpapershotgun.com/feed", "Rock Paper Shotgun", "--c-rps")

@source("Humble Bundle", "--c-humble")
def fetch_humble():
    """Scrape Humble Bundle software listings."""
    url = "https://www.humblebundle.com/software"
    try:
        r = http_get(url)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
    except Exception as e:
        log(f"Humble scrape failed: {e}")
        return []
    out = []
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(r.text, "html.parser")
    # Humble's bundle cards are JSON-blob driven; do a permissive scrape via JSON-LD or anchor scan.
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/software/" not in href: continue
        if href in seen: continue
        seen.add(href)
        title = clean_text(a.get_text())
        if not title or len(title) < 6 or len(title) > 100: continue
        if href.startswith("/"): href = "https://www.humblebundle.com" + href
        item = make_item(
            url=href, title=title,
            summary="Humble software bundle — pay-what-you-want tiers.",
            source="Humble Bundle", color_var="--c-humble", ts=now_ts(),
            extra_meta="bundle",
        )
        item["tags"].extend(["freebie"])
        item["freebie_label"] = "Bundle"
        out.append(item)
        if len(out) >= 4: break
    return out

@source("Hugging Face", "--c-huggingface")
def fetch_huggingface():
    """HF blog RSS + recent trending models on relevant tags."""
    items: list[dict] = []
    # 1. Blog RSS
    try:
        items.extend(parse_rss("https://huggingface.co/blog/feed.xml", "Hugging Face", "--c-huggingface", max_items=6))
    except Exception as e:
        log(f"HF blog RSS failed: {e}")
    # 2. Recent trending models on relevant tags
    try:
        from huggingface_hub import HfApi
        api = HfApi()
        for tag in ("text-to-3d", "image-to-3d", "text-to-image"):
            try:
                models = list(api.list_models(filter=tag, sort="downloads", direction=-1, limit=3))
            except Exception:
                continue
            for m in models:
                mid = getattr(m, "modelId", None) or getattr(m, "id", None)
                if not mid: continue
                url = f"https://huggingface.co/{mid}"
                downloads = getattr(m, "downloads", 0) or 0
                items.append(make_item(
                    url=url, title=mid,
                    summary=f"Trending {tag} model on Hugging Face.",
                    source="Hugging Face", color_var="--c-huggingface", ts=now_ts(),
                    extra_meta=f"{downloads:,} downloads" if downloads else tag,
                ))
    except ImportError:
        log("huggingface_hub not installed — skipping HF model fetch")
    except Exception as e:
        log(f"HF model API failed: {e}")
    # Dedup by id
    seen = set()
    out = []
    for it in items:
        if it["id"] in seen: continue
        seen.add(it["id"])
        out.append(it)
    return out[:MAX_ITEMS_PER_SOURCE]

@source("GitHub", "--c-github")
def fetch_github_trending():
    """GitHub search per topic — recently-created repos with stars threshold."""
    from datetime import timedelta
    import requests
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    seen_ids = set()
    out: list[dict] = []
    for topic in GITHUB_TOPICS:
        q = f"topic:{topic} created:>{cutoff} stars:>=20"
        try:
            r = requests.get(
                "https://api.github.com/search/repositories",
                params={"q": q, "sort": "stars", "order": "desc", "per_page": 3},
                headers=headers, timeout=HTTP_TIMEOUT,
            )
            if r.status_code != 200:
                log(f"GitHub topic '{topic}' returned {r.status_code}")
                continue
            data = r.json()
        except Exception as e:
            log(f"GitHub topic '{topic}' failed: {e}")
            continue
        for repo in data.get("items", [])[:3]:
            full_name = repo.get("full_name", "")
            url = repo.get("html_url", "")
            iid = short_id(url)
            if iid in seen_ids: continue
            seen_ids.add(iid)
            desc = repo.get("description") or "GitHub repo"
            stars = repo.get("stargazers_count", 0)
            lang = repo.get("language") or ""
            ts_iso = repo.get("created_at") or ""
            try:
                ts = int(datetime.fromisoformat(ts_iso.replace("Z", "+00:00")).timestamp())
            except Exception:
                ts = now_ts()
            item = make_item(
                url=url, title=full_name,
                summary=clean_text(desc)[:240],
                source="GitHub", color_var="--c-github", ts=ts,
                extra_meta=f"+{stars}★" + (f" · {lang}" if lang else ""),
            )
            item["tags"].append("github")
            out.append(item)
        if len(out) >= MAX_ITEMS_PER_SOURCE: break
    return out[:MAX_ITEMS_PER_SOURCE]

@source("X", "--c-x")
def fetch_x():
    """X / Twitter via API v2 (X_BEARER_TOKEN) or nitter RSS (NITTER_INSTANCE)."""
    handles = read_accounts()
    if not handles:
        log("X: no handles in accounts.txt — skipping")
        return []

    bearer = os.environ.get("X_BEARER_TOKEN")
    nitter = os.environ.get("NITTER_INSTANCE", "").rstrip("/")

    if bearer:
        return _x_via_api(handles, bearer)
    if nitter:
        return _x_via_nitter(handles, nitter)

    log("X: no X_BEARER_TOKEN or NITTER_INSTANCE set — skipping (set one to enable)")
    return []

def _x_via_api(handles: list[str], bearer: str) -> list[dict]:
    out: list[dict] = []
    headers = {"Authorization": f"Bearer {bearer}"}
    for handle in handles[:6]:  # free tier reads are scarce
        try:
            r = http_get(f"https://api.twitter.com/2/users/by/username/{handle}", headers=headers)
            if r.status_code != 200:
                continue
            uid = r.json().get("data", {}).get("id")
            if not uid: continue
            r2 = http_get(
                f"https://api.twitter.com/2/users/{uid}/tweets?max_results=5&tweet.fields=created_at,public_metrics",
                headers=headers,
            )
            if r2.status_code != 200:
                continue
            for tw in r2.json().get("data", []):
                tid = tw.get("id")
                text = clean_text(tw.get("text", ""))
                if not tid or not text: continue
                ts_iso = tw.get("created_at", "")
                try:
                    ts = int(datetime.fromisoformat(ts_iso.replace("Z", "+00:00")).timestamp())
                except Exception:
                    ts = now_ts()
                metrics = tw.get("public_metrics", {})
                likes = metrics.get("like_count", 0)
                item = make_item(
                    url=f"https://x.com/{handle}/status/{tid}",
                    title=text[:120] + ("…" if len(text) > 120 else ""),
                    summary=text[:280],
                    source=f"@{handle}", color_var="--c-x", ts=ts,
                    extra_meta=f"{likes:,} likes" if likes else "X post",
                )
                item["tags"].append("x")
                out.append(item)
        except Exception as e:
            log(f"X api failed for @{handle}: {e}")
    return out

def _x_via_nitter(handles: list[str], nitter_base: str) -> list[dict]:
    out: list[dict] = []
    for handle in handles:
        try:
            items = parse_rss(f"{nitter_base}/{handle}/rss", f"@{handle}", "--c-x", max_items=4)
            for it in items:
                it["tags"].append("x")
                # Rewrite link from nitter back to x.com so phones open the X app
                it["url"] = it["url"].replace(nitter_base, "https://x.com")
            out.extend(items)
        except Exception as e:
            log(f"X nitter failed for @{handle}: {e}")
    return out

def read_accounts() -> list[str]:
    if not ACCOUNTS_PATH.exists():
        return []
    handles = []
    for line in ACCOUNTS_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"): continue
        handles.append(line.lstrip("@"))
    return handles

# ============================================================================
# Scoring + tagging
# ============================================================================
def score_item(item: dict) -> None:
    text = (item["title"] + " " + item["summary"]).lower()

    # Tag by category keywords
    for cat, patterns in CATEGORY_KEYWORDS.items():
        for p in patterns:
            if re.search(p, text):
                if cat not in item["tags"]:
                    item["tags"].append(cat)
                break

    # Auto tags
    if item["source"] == "Humble Bundle" and "freebie" not in item["tags"]:
        item["tags"].append("freebie")

    # Project + impact
    best_project, best_impact = None, "none"
    for proj_name, profile in PROJECTS.items():
        kw_hits = sum(1 for k in profile["keywords"] if k in text)
        combo_hit = any(all(part in text for part in combo) for combo in profile["priority_combos"])
        if combo_hit:
            return _set_project(item, proj_name, "high", best_project)
        if kw_hits >= 2:
            return _set_project(item, proj_name, "high", best_project)
        if kw_hits == 1 and best_impact != "high":
            best_project, best_impact = proj_name, "med"
        elif "freebie" in item["tags"] and best_impact == "none" and proj_name == "Game Dev":
            best_project, best_impact = "Game Dev", "med"
    item["project"] = best_project
    item["impact"] = best_impact

def _set_project(item: dict, project: str, impact: str, prev_project: str | None) -> None:
    item["project"] = project
    item["impact"] = impact

# ============================================================================
# Thumbnails
# ============================================================================
def fetch_thumb(item: dict) -> None:
    """Best-effort og:image fetch. Sets item['thumb'] to relative path or leaves None."""
    try:
        r = http_get(item["url"], timeout=6)
        if r.status_code != 200: return
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(r.text, "html.parser")
        og = (soup.find("meta", property="og:image") or
              soup.find("meta", attrs={"name": "twitter:image"}) or
              soup.find("meta", property="og:image:url"))
        if not og: return
        img_url = og.get("content")
        if not img_url: return
        if img_url.startswith("//"): img_url = "https:" + img_url
        elif img_url.startswith("/"):
            from urllib.parse import urlparse
            p = urlparse(item["url"])
            img_url = f"{p.scheme}://{p.netloc}{img_url}"
        thumb_id = item["id"]
        # Save with whatever extension the URL hints at, fall back to .jpg
        ext = ".jpg"
        for cand in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            if cand in img_url.lower(): ext = cand; break
        out_path = THUMBS_DIR / f"{thumb_id}{ext}"
        if not out_path.exists():
            ir = http_get(img_url, timeout=6)
            if ir.status_code != 200: return
            ct = ir.headers.get("Content-Type", "")
            if not ct.startswith("image/"): return
            out_path.write_bytes(ir.content)
        item["thumb"] = f"thumbs/{out_path.name}"
    except Exception as e:
        log(f"thumb fetch failed for {item['url']}: {e}")

# ============================================================================
# Render
# ============================================================================
def build_headline(items: list[dict]) -> tuple[str, str]:
    n = len(items)
    if n == 0:
        return ("Nothing new today.", "Try <code>--lookback 48</code> for a wider window.")
    high = [it for it in items if it["impact"] == "high"]
    freebies = [it for it in items if "freebie" in it["tags"]]
    pieces = []
    if high:
        pieces.append(f"{len(high)} high-impact pick{'s' if len(high) != 1 else ''}")
    if freebies:
        pieces.append(f"{len(freebies)} freebie{'s' if len(freebies) != 1 else ''}")
    if not pieces:
        return (f"{n} new game dev items <em>worth a skim</em>.", f"{n} items collected. The picks below are sorted by impact.")
    headline = f"{', '.join(pieces)} <em>worth a skim</em>."
    sub = f"{n} new items. Top picks below — skim the rest in 2 minutes."
    return (headline, sub)

def render(template: str, tiles: list[dict], stats: dict, generated_at_iso: str,
           generated_at_pretty: str, headline: str, subtitle: str) -> str:
    payload = json.dumps(tiles, ensure_ascii=False, separators=(",", ":"))
    stats_payload = json.dumps(stats, ensure_ascii=False, separators=(",", ":"))
    out = template
    out = out.replace("{{tiles_json}}", payload)
    out = out.replace("{{stats_json}}", stats_payload)
    out = out.replace("{{generated_at}}", generated_at_iso)
    out = out.replace("{{generated_at_pretty}}", generated_at_pretty)
    out = out.replace("{{headline_json}}", json.dumps(headline, ensure_ascii=False))
    out = out.replace("{{subtitle_json}}", json.dumps(subtitle, ensure_ascii=False))
    return out

# ============================================================================
# Git push
# ============================================================================
def git_push() -> bool:
    def run(cmd: list[str]) -> tuple[int, str]:
        p = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
        return p.returncode, (p.stdout + p.stderr).strip()

    rc, out = run(["git", "status", "--porcelain"])
    if rc != 0:
        log(f"git status failed: {out}")
        return False
    if not out.strip():
        log("nothing to commit")
        return True

    msg = f"digest {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
    rc, _ = run(["git", "add", "index.html", "thumbs"])
    if rc != 0:
        log("git add failed")
        return False
    rc, out = run(["git", "commit", "-m", msg])
    if rc != 0:
        log(f"git commit failed: {out}")
        return False

    # Detect remote — if missing, skip push gracefully
    rc, _ = run(["git", "remote", "get-url", "origin"])
    if rc != 0:
        log("no git remote — commit made locally; add a remote and push manually")
        return False

    rc, out = run(["git", "push"])
    if rc != 0:
        log(f"git push failed: {out}")
        log("→ try: gh repo create riamont/signal-digest --public --source=. --remote=origin --push")
        return False
    return True

# ============================================================================
# Main
# ============================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description="Generate the Signal digest.")
    ap.add_argument("--lookback", type=int, default=24, help="hours to look back (default: 24)")
    ap.add_argument("--source", type=str, default=None, help="run only one source by name (case-insensitive)")
    ap.add_argument("--no-thumbs", action="store_true", help="skip og:image thumbnail fetching")
    ap.add_argument("--no-push", action="store_true", help="write index.html locally but don't commit/push")
    args = ap.parse_args()

    THUMBS_DIR.mkdir(exist_ok=True)
    if not TEMPLATE_PATH.exists():
        print(f"[error] template.html not found at {TEMPLATE_PATH}", file=sys.stderr)
        return 1

    print(f"\n→ Signal digest · lookback {args.lookback}h · {datetime.now().strftime('%a %b %d · %H:%M')}\n", flush=True)

    sources_to_run = SOURCES
    if args.source:
        sources_to_run = [s for s in SOURCES if args.source.lower() in s["name"].lower()]
        if not sources_to_run:
            print(f"[error] no source matches '{args.source}'. Available: {', '.join(s['name'] for s in SOURCES)}", file=sys.stderr)
            return 1

    # ---------- Phase 1: fetch sources in parallel ----------
    t0 = time.time()
    print(f"[1/4] Fetching {len(sources_to_run)} source{'s' if len(sources_to_run) != 1 else ''}…", flush=True)
    all_items: list[dict] = []
    failed_sources: list[str] = []

    with ThreadPoolExecutor(max_workers=8) as ex:
        future_map = {ex.submit(s["fn"]): s for s in sources_to_run}
        for fut in as_completed(future_map):
            s = future_map[fut]
            try:
                items = fut.result() or []
                log(f"{s['name']:20s} {len(items)} items")
                all_items.extend(items)
            except Exception as e:
                log(f"{s['name']:20s} FAILED: {e}")
                failed_sources.append(s["name"])
    fetch_secs = time.time() - t0

    # ---------- Phase 2: filter + score + dedup ----------
    t1 = time.time()
    print(f"\n[2/4] Filtering, scoring, deduping…", flush=True)
    cutoff = now_ts() - args.lookback * 3600
    filtered = [it for it in all_items if it["ts"] >= cutoff]
    log(f"{len(filtered)} items in last {args.lookback}h (was {len(all_items)})")

    seen = set()
    deduped = []
    for it in filtered:
        if it["id"] in seen: continue
        seen.add(it["id"])
        deduped.append(it)
    log(f"{len(deduped)} after dedup")

    for it in deduped:
        score_item(it)

    # Sort: high impact first, then medium, then by recency
    impact_rank = {"high": 0, "med": 1, "none": 2}
    deduped.sort(key=lambda it: (impact_rank[it["impact"]], -it["ts"]))
    deduped = deduped[:MAX_TILES]
    for i, it in enumerate(deduped):
        it["fb"] = i % 10
        it["age_label"] = age_label(it["ts"])

    score_secs = time.time() - t1

    # ---------- Phase 3: thumbnails ----------
    t2 = time.time()
    if args.no_thumbs:
        print(f"\n[3/4] Skipping thumbnails (--no-thumbs)", flush=True)
    else:
        print(f"\n[3/4] Fetching {len(deduped)} og:images…", flush=True)
        with ThreadPoolExecutor(max_workers=10) as ex:
            futs = [ex.submit(fetch_thumb, it) for it in deduped]
            for _ in as_completed(futs):
                pass
        log(f"{sum(1 for it in deduped if it['thumb'])} thumbs saved")
    thumb_secs = time.time() - t2

    # ---------- Phase 4: render + push ----------
    t3 = time.time()
    print(f"\n[4/4] Rendering…", flush=True)
    stats = {
        "total": len(deduped),
        "high_impact": sum(1 for it in deduped if it["impact"] == "high"),
        "freebies": sum(1 for it in deduped if "freebie" in it["tags"]),
        "ai_tools": sum(1 for it in deduped if "ai" in it["tags"] or "llm" in it["tags"]),
        "source_health": {
            "ok": len(SOURCES) - len(failed_sources),
            "total": len(SOURCES),
            "failed": failed_sources,
        },
    }
    headline, subtitle = build_headline(deduped)
    now_dt = datetime.now()
    generated_at_iso = now_dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    generated_at_pretty = now_dt.strftime("%a %b %d · %H:%M %Z").strip("· ").rstrip()
    if not now_dt.strftime("%Z"):
        generated_at_pretty = now_dt.strftime("%a %b %d · %H:%M")

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    html = render(template, deduped, stats, generated_at_iso, generated_at_pretty, headline, subtitle)
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    render_secs = time.time() - t3
    log(f"wrote {OUTPUT_PATH.relative_to(REPO_ROOT)} ({len(html):,} bytes)")

    # ---------- Push ----------
    push_secs = 0.0
    if args.no_push:
        print(f"\n[push] Skipped (--no-push). Open: file://{OUTPUT_PATH}", flush=True)
    else:
        t4 = time.time()
        print(f"\n[push] git add + commit + push…", flush=True)
        ok = git_push()
        push_secs = time.time() - t4
        if ok:
            print(f"\n→ https://riamont.github.io/signal-digest", flush=True)

    # ---------- Summary ----------
    total = fetch_secs + score_secs + thumb_secs + render_secs + push_secs
    print(f"\n┌─ timing ──────────────────────", flush=True)
    print(f"│ fetch    {fetch_secs:5.1f}s", flush=True)
    print(f"│ score    {score_secs:5.1f}s", flush=True)
    print(f"│ thumbs   {thumb_secs:5.1f}s", flush=True)
    print(f"│ render   {render_secs:5.1f}s", flush=True)
    if not args.no_push:
        print(f"│ push     {push_secs:5.1f}s", flush=True)
    print(f"└─ total    {total:5.1f}s\n", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
