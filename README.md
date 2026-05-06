# Signal — One-Shot Game Dev + AI Digest

Manual game dev + AI digest published to GitHub Pages so you can read it on your phone.

**Live URL:** https://riamont.github.io/signal-digest

## Quick start

```bash
pip install -r requirements.txt
python signal.py                  # default 24h lookback, push to Pages
python signal.py --lookback 48    # last 48 hours
python signal.py --no-push        # local preview, don't commit/push
python signal.py --source github  # one source only (debugging)
python signal.py --no-thumbs      # skip og:image fetching (faster)
```

After a push, GitHub Pages rebuilds in ~30 seconds. Open the URL above on your phone.

## Sources

- GameFromScratch (RSS)
- 80 Level (RSS)
- Game Developer (RSS)
- GamesIndustry.biz (RSS)
- Polygon (RSS)
- Rock Paper Shotgun (RSS)
- Humble Bundle Software (scrape)
- Hugging Face (blog RSS + model search via `huggingface_hub`)
- GitHub Trending (Search API per topic, stars threshold)
- X / Twitter (curated handles in `accounts.txt`)

### X (Twitter) auth

X locked down its API in 2023. Two paths supported:

1. **`X_BEARER_TOKEN`** env var — official X API v2. Free tier reads ~1500 posts/month.
2. **`NITTER_INSTANCE`** env var (e.g. `https://nitter.example.com`) — scrape user timelines via a working nitter mirror.

If neither is set, X is skipped and the source health pill shows `10 / 11 sources`. Spec § "Failure modes".

## Project profiles (impact scoring)

- **Bigwood** — Unity HDRP, atmospheric horror, fog, environment art, TRELLIS, Blender. Auto-high on `[unity, hdrp]`, `[unity, fog]`, `[unity, horror]`, `[trellis, character]`, `[hdrp, environment]`.
- **Game Dev** — engine-agnostic catch-all.

Profiles are hardcoded at the top of `signal.py`. Edit there to retune.

## Layout

```
signal-digest/
├── signal.py          # the entire script
├── template.html      # v8 mockup with {{placeholders}}
├── accounts.txt       # X handles, one per line
├── requirements.txt
├── spec.md            # the full spec
├── index.html         # generated output (committed by signal.py)
├── thumbs/            # generated og:image thumbnails
└── README.md
```

## Bookmarks

Bookmarks live in browser localStorage on whatever device you save from. No cross-device sync. Use the **Bookmarks** tab → format toggle (Chat / Markdown / Links / As prompt) → **Copy all**.
