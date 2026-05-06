# Signal — One-Shot Digest (Phone-Readable)

**A manual game dev + AI digest that publishes to a phone-readable URL.** Run it when you want one. No scheduling, no cron. Each run scrapes, generates a self-contained HTML file, and pushes it to GitHub Pages — so you can read the latest digest from your phone at `https://{username}.github.io/signal-digest`.

| | |
|---|---|
| **Owner** | Riri / disp-leg |
| **Project** | Bigwood (Unity HDRP) + general game dev tracking |
| **When it runs** | Manually, whenever you ask Claude Code to run it |
| **Output** | Pushed to GitHub Pages — readable on phone at a permanent URL |
| **Stack** | Python script + git push. No Actions, no servers. |

**The mental model.** Think of it like updating a personal landing page. You run the script on a laptop, it writes new content, pushes to GitHub, Pages auto-rebuilds in ~30 seconds. You open the URL on your phone and the latest digest is there. No automation — but no infrastructure to maintain either.

---

## 01 · Goal

A no-cron version of Signal that's still phone-readable.

- **No GitHub Actions, no scheduling** — you trigger each run yourself by running `python signal.py` on a laptop
- **Output goes to GitHub Pages** so the URL is reachable from your phone, anywhere
- **Bookmarks persist in the browser** — they live in localStorage on whatever device you bookmark from. Phone bookmarks stay on your phone, laptop bookmarks stay on your laptop. (Cross-device sync would need a backend, which this version skips.)
- **Each run replaces the previous digest** — there's no archive. Run again tomorrow, today's digest is gone.

If you want it to update on its own twice a day, that's the full spec (`signal-build-spec.md`). This version trades automation for simplicity.

---

## 02 · Sources

Same eleven sources as the full version.

| Source | Access |
|---|---|
| GameFromScratch | https://gamefromscratch.com (RSS: `/feed`) |
| 80 Level | https://80.lv (RSS available) |
| Game Developer | https://www.gamedeveloper.com (RSS) |
| GamesIndustry.biz | https://www.gamesindustry.biz (RSS) |
| Polygon | https://www.polygon.com (RSS) |
| Rock Paper Shotgun | https://www.rockpapershotgun.com (RSS) |
| Unreal Free Monthly | https://www.unrealengine.com/marketplace/en-US/free-for-the-month (scrape) |
| Humble Bundle | https://www.humblebundle.com/software (scrape) |
| Hugging Face | `huggingface_hub` API + blog RSS |
| GitHub Trending | GitHub Search API filtered by topics + stars |
| Bluesky | AT Protocol API + curated handle list |

### Lookback window

Default: **last 24 hours.** Override at runtime: `python signal.py --lookback 48`.

### GitHub topic filters

- **Languages:** `python`, `c#`, `typescript`, `rust`, `glsl`, `hlsl`
- **Topics:** `unity`, `unreal-engine`, `blender`, `gamedev`, `horror-game`, `llm`, `mcp`, `claude`, `comfyui`, `3d-generation`
- **Threshold:** ≥50 stars gained in last 7 days, OR new repo (<30 days) with ≥100 total stars

### Bluesky curated accounts

`accounts.txt`, one handle per line.

---

## 03 · Scoring

Same as the full spec.

### Categories (multi-tag allowed)

| Tag | Keywords |
|---|---|
| `[freebie]` | free, giveaway, free for the month, sale, bundle, discount, humble |
| `[engines]` | Unity, Unreal, UE5, HDRP, Blender, Godot, Houdini, Substance, ZBrush |
| `[assets]` | Megascans, Quixel, Kitbash3D, NatureManufacture, Polyhaven, Sketchfab, Fab |
| `[ai]` `[llm]` | LLM, AI, generative, ComfyUI, Stable Diffusion, TRELLIS, MetaHuman, image-to-3D, transformers, diffusion, fine-tuning, LoRA |
| `[tutorial]` | tutorial, tips, workflow, pipeline, technique, breakdown, postmortem, devlog |
| `[horror]` | horror, atmospheric, environment art, lighting, shader, terrain, photoreal |
| `[github]` | Any repo from GitHub Trending |
| `[bluesky]` | Any post from a tracked Bluesky handle |

### Project profiles

Hardcoded at the top of `signal.py`:

```python
PROJECTS = {
    "Bigwood": {
        "keywords": ["unity", "hdrp", "volumetric fog", "shader graph", "terrain",
                     "environment art", "pacific northwest", "atmospheric", "horror",
                     "twin peaks", "lighting", "post-processing", "metahuman",
                     "trellis", "character pipeline", "blender"],
        "priority_combos": [
            ("unity", "hdrp"),
            ("unity", "fog"),
            ("unity", "horror"),
            ("trellis", "character"),
            ("hdrp", "environment"),
        ],
    },
    "Game Dev": {
        "keywords": ["game dev", "gamedev", "unreal", "ue5", "godot", "indie",
                     "engine", "level design", "narrative", "postmortem", "gdc"],
        "priority_combos": [],
    },
}
```

### Thresholds

- **High (amber pill):** 2+ keywords match OR matches a priority combo
- **Medium (blue pill):** 1 keyword matches, or `[freebie]` and broadly relevant
- **None:** no impact badge, item still shown

---

## 04 · UI Spec

Use `signal-digest-v8.html` as the **definitive visual reference**. The Python script's job is to produce an HTML file that matches it — same layout, same tokens, same interactions — but with real data instead of the mockup's hardcoded tiles.

### What stays the same as v8

- Top bar (brand · tab nav · source health pill)
- Hero section (eyebrow, headline, subtitle, 4 stat cards)
- Filter pills (categories + Bigwood / Game Dev)
- Tile grid with featured tile spanning 2 columns
- Tile anatomy: thumbnail, source badge, impact badge, freebie ribbon, body, two actions
- Bookmarks tab with format toggle (Chat / Markdown / Links / As prompt)
- Geist + Geist Mono typography
- Color palette and tokens

### What's different in this version

- **No "Archive" tab** — there's no history beyond this run. Remove that tab.
- **Footer line:** `Generated {timestamp} · disp-leg/signal-digest` instead of "next run"
- **Stats** computed from this run only
- **Source health pill** — shows source count for this run (e.g. "10 / 11 sources" if Bluesky failed). Hover lists which failed.
- **Mobile-first matters more** — since the primary read surface is your phone. Confirm the layout works at 375px wide. Featured tile collapses to single column. Filter row scrolls horizontally without overflow. Touch targets ≥44px.

### Output

A single `index.html` (named `index.html`, not `signal-digest.html`, so GitHub Pages serves it as the root) committed to the `main` branch of a public GitHub repo named `signal-digest`. Pages serves it at `https://{username}.github.io/signal-digest`.

The file is fully self-contained: all CSS inline, all data inline as JSON in a `<script>` tag, no external requests except for clicking links and loading the Geist font from Google Fonts.

### Format outputs (Bookmarks tab — exact templates)

**Chat format**

```
Here are N game dev items I saved from Signal today:

1. {Title}
   Source: {Source}
   Why: {Summary}
   → {URL}

2. ...
```

**Markdown**

```markdown
## Game Dev Bookmarks — {Date}

### 1. [{Title}]({URL})
**Source:** {Source}
{Summary}
```

**Links only**

```
{URL}
{URL}
```

**As prompt**

```
I'm working on Bigwood, a Unity HDRP horror game. I bookmarked these N
items from my game dev digest. Please research them deeper and tell me:

1. How they're directly relevant to Bigwood's needs
2. Whether they overlap or address different problems
3. What concrete next step I should take with each

Items:
1. {Title} ({Source})
   {URL}
   {Summary}
```

---

## 05 · Architecture

### Repo / file layout

```
signal-digest/
├── signal.py              # the entire script
├── accounts.txt           # bluesky handles, one per line
├── template.html          # the v8 mockup with {{placeholders}}
├── requirements.txt       # feedparser, requests, beautifulsoup4, huggingface_hub, atproto, gitpython
├── index.html             # generated output (committed by signal.py)
├── thumbs/                # generated thumbnails (committed by signal.py)
├── .gitignore             # ignore __pycache__, .env, etc
└── README.md              # one-liner usage
```

### One-time setup (Claude Code handles this)

1. Create a public repo `signal-digest` on GitHub
2. Clone locally
3. Add `signal.py`, `template.html`, `accounts.txt`, etc.
4. Initial commit and push
5. Enable GitHub Pages in repo settings → source: `main` branch / root
6. Confirm `https://{username}.github.io/signal-digest` returns a placeholder

### How signal.py works (per run)

1. **Parse CLI args** (`--lookback`, `--source`, `--no-push`)
2. **Fetch sources in parallel** with `concurrent.futures.ThreadPoolExecutor`
3. **Filter** to lookback window
4. **Score** each item against categories and project profiles
5. **Fetch og:image** for each item, save to `thumbs/{hash}.jpg` (best-effort, fallback to gradient)
6. **Render** `template.html` with `{{tiles_json}}`, `{{stats_json}}`, `{{generated_at}}` substitutions
7. **Write** `index.html`
8. **Git commit + push** to `main` (unless `--no-push` was passed)
9. **Print** the live URL: `→ https://disp-leg.github.io/signal-digest`

### CLI

```bash
python signal.py                      # default 24h lookback, push to Pages
python signal.py --lookback 48        # last 48 hours
python signal.py --source github      # one source only (debugging)
python signal.py --no-thumbs          # skip og:image fetching (faster)
python signal.py --no-push            # write index.html locally, don't push
```

### Why no-push matters

While iterating with Claude Code, `--no-push` lets you preview the file locally without polluting commit history. Once it looks right, run again without the flag to publish.

### Authentication

Use either:

- **HTTPS with a Personal Access Token** stored in macOS Keychain / Windows Credential Manager (the default on most dev machines)
- **SSH key** if Riri already has one set up

Claude Code should detect what's already configured rather than asking. If neither works, fall back to printing instructions and skip the push step.

### Performance

Should complete in under 45 seconds end-to-end:

- Scraping: 15–25 seconds (parallelized)
- og:image fetching: 10–15 seconds for ~30 items in parallel
- Render + write: <1 second
- Git commit + push: 2–5 seconds
- Pages rebuild: ~30 seconds (happens after the script exits, not blocking)

### Failure modes

- **One source fails:** log it, continue, show "X / 11 sources" in the UI
- **No items found:** still produce `index.html`, with empty state ("Nothing new in the last 24 hours — try `--lookback 48`")
- **Git push fails:** print the local file path and the git error; don't crash. User can fix auth and re-run.
- **og:image fails:** fall back to gradient thumbnails (already in v8)

---

## 06 · Prompt for Claude Code

> Everything above is context. The block below is what you paste.

```
You're building Signal — a one-shot game dev + AI digest that publishes
to GitHub Pages so I can read it on my phone.

Read the attached spec (signal-oneshot-pages-spec.md) and the v8 HTML
mockup (signal-digest-v8.html) before writing any code. The spec is
the source of truth. The HTML is the visual ground truth.

This is the SIMPLE version — no cron, no GitHub Actions. One Python
script I run manually on my laptop. The script generates index.html
and pushes it to a GitHub Pages repo so the latest digest is always
at a permanent URL I can open on my phone.

What I need from you:
1. Create a public GitHub repo called signal-digest under my account
   (disp-leg). Initialize it locally.
2. Build signal.py, template.html, accounts.txt, requirements.txt.
3. The first run should generate index.html, commit, push, and print
   the Pages URL.
4. Help me enable GitHub Pages in repo settings (point at main branch
   root) — walk me through if it can't be done via CLI.

Sources to scrape (full list and access patterns in section 02):
GameFromScratch, 80 Level, Game Developer, GamesIndustry.biz, Polygon,
Rock Paper Shotgun, Unreal Free Monthly, Humble Bundle, Hugging Face,
GitHub Trending, Bluesky.

Project profiles for impact scoring (section 03):
- BIGWOOD: Unity, HDRP, atmospheric horror, fog, environment art,
  TRELLIS, Blender — auto-high if [Unity, HDRP] or [TRELLIS, character]
- GAME DEV: catch-all for engine-agnostic items worth knowing

Visual spec: match signal-digest-v8.html exactly. Geist + Geist Mono,
warm off-white background (#fafaf7), tile-based grid with thumbnails,
two actions per tile (Open link + Bookmark). Bookmarks tab is the
copy surface — see section 04 for the four format templates.
Mobile-first matters: confirm the layout works at 375px wide.

Bookmarks are localStorage-only and stay on whatever device the user
bookmarks from. No cross-device sync.

Approach:
1. Convert signal-digest-v8.html into template.html with {{tiles_json}}
   placeholder in a <script> tag, plus {{stats_json}} and
   {{generated_at}}.
2. Build signal.py to scrape, score, render, write index.html, then
   git commit + push.
3. CLI flags: --lookback, --source, --no-thumbs, --no-push.

Before coding:
1. Confirm you've read both attachments
2. Show me your plan for the script structure (functions, files) before
   writing code
3. Ask any clarifying questions about ambiguous parts
4. Confirm what auth setup I have for GitHub (SSH? HTTPS+token?) — if
   neither, walk me through setting one up before we start coding

When you're done:
1. Run `python signal.py --lookback 48`
2. Show me the resulting URL
3. Open the URL on my laptop and confirm it looks like the v8 mockup
4. Tell me how long each phase took (scrape, render, push, Pages
   rebuild)

Begin.
```

**Attachments to drop into the Claude Code session:**

- `signal-oneshot-pages-spec.md` (this document)
- `signal-digest-v8.html` (visual reference)

---

## How you'll actually use this

Once it's set up:

1. Open laptop, terminal, `cd ~/signal-digest`
2. `python signal.py`
3. Wait ~45 seconds, see the URL printed
4. Open phone, browser, navigate to `https://disp-leg.github.io/signal-digest`
5. Latest digest is there. Bookmark items, copy them out via the Bookmarks tab.

Tomorrow, repeat steps 1–4. Yesterday's digest is gone, today's is at the same URL.

If you want it auto-updating without touching the laptop, that's the full spec (`signal-build-spec.md`). This version trades that for "no infrastructure to maintain."

---

## Comparison: full vs one-shot vs one-shot-pages

| | Full | One-shot (local) | **One-shot (Pages)** |
|---|---|---|---|
| Trigger | 2× daily cron | Manual, local file | **Manual, public URL** |
| Hosting | GitHub Pages | Local file | **GitHub Pages** |
| Phone-readable | Yes | No | **Yes** |
| Bookmarks survive | Across runs | Within one digest | **Within one digest, per device** |
| Setup | Repo, secrets, Actions | `pip install` only | **Repo + Pages enabled, no Actions** |
| Build time (Claude Code) | ~hours, 5 phases | ~30 minutes | **~45 minutes** |

---

*End of spec · Signal one-shot Pages v0.1 · Build with Claude Code*
