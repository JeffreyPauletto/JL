# Japanorama (offline)

Race the bot from Nishi-Ōyama to Wakkanai, with no network needed. Open the site once online (phone or desktop), then
install it ("Add to Home screen" / "Install app"); after that it works offline, e.g. on a flight.

- `index.html`, `fonts/`, `worker.js`, `sw.js`, `bundle.json`, `photos/`, `photos.json`, `pyodide/`: the app, built by
  `src/build/offline_app.py`. The referee is the same Python engine as the refereed races (`src/engine/ref.py` via
  `src/engine/offline.py`), run in the browser with Pyodide. Every finished race is verified with `verify.py` and added to the
  in-app Season records.
- Races live in the browser's storage on each device. Use **Races → Export** to move results to another device or to Claude.
- `src/`: engine, game data, the page (`src/page/app/`: markup, styles, scripts, icons, fonts, tests), build and Season-records
  scripts. Rebuild from a clone, with nothing else needed: `python3 src/build/offline_app.py <outdir>`, then copy the output
  over the repo root.
- Fonts: Zen Kaku Gothic New (long vowels added), Instrument Sans, IBM Plex Mono; pictograms from Noto Emoji plus some drawn for
  the game. All under the SIL Open Font License (`fonts/OFL-*.txt`). Station photos: Wikimedia Commons, credits in `photos.json`.
