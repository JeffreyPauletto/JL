# Japanorama (offline)

Race the bot from Nishi-Ōyama to Wakkanai, with no network needed. Open the site once online (phone or desktop), then
install it ("Add to Home screen" / "Install app"); after that it works offline, e.g. on a flight.

- `index.html`, `fonts/`, `worker.js`, `sw.js`, `bundle.json`, `places.json`, `photos/`, `photos.json`, `pyodide/`: the app, built by
  `src/build/offline_app.py`. The referee is the same Python engine as the refereed races (`src/engine/ref.py` via
  `src/engine/offline.py`), run in the browser with Pyodide. Every finished race is verified with `verify.py` and added to the
  in-app Season records.
- Races live in the browser's storage on each device. Since app 1.12 a connected device (Races → Sync between devices, with a
  GitHub token of its own) also saves every finished race, and the players and seasons, to this repo's `saves` branch and picks
  up what the other devices saved (`src/page/app/js/42-sync.js`; `sync_*` in `src/engine/offline.py`; test:
  `src/page/app/test/sync.py`). **Races → Export and import** still moves results by file.
- `src/`: engine, game data, the page (`src/page/app/`: markup, styles, scripts, icons, fonts, tests), build and Season-records
  scripts. Rebuild from a clone, with nothing else needed: `python3 src/build/offline_app.py <outdir>`, then copy the output
  over the repo root.
- Since app 1.8 a challenge attempt plays out try by try and stops when there is something to decide (`src/data/live.json`:
  how each one behaves; `src/engine/game.py`, `lv_*`). Tests: `src/tests/`, `src/page/app/test/`.
- Since app 1.9 neither team is told what the other is attempting while a race runs, only where it is and what it completes
  (`att_hidden` in `src/engine/game.py`; test: `src/tests/t_hidden.py`). After the race the replay shows everything.
- The app needs no Python packages. The tests and the font and photo tools do: `bash src/build/env.sh` puts them in `src/.venv`
  (from `src/requirements.txt`); then run the tools with `src/.venv/bin/python`.
- `places.json`: real temples, beaches, lighthouses and other places near stations, from OpenStreetMap
  (© OpenStreetMap contributors, Open Database License: see `places-license.txt`), some names from Wikidata (CC0).
- Fonts: Zen Kaku Gothic New (long vowels added), Instrument Sans, IBM Plex Mono; pictograms from Noto Emoji plus some drawn for
  the game. All under the SIL Open Font License (`fonts/OFL-*.txt`). Station photos: Wikimedia Commons, credits in `photos.json`.
