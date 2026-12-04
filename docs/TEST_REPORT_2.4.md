# TitikRupa 2.4 — Test Report

## Automated checks executed

- `node --check static/app.js` — passed.
- `python -m compileall -q .` — passed.
- `PYTHONPATH=. pytest -q` — **31 passed**.
- Local FastAPI smoke test — `GET /` returned HTTP 200.
- Static asset smoke test — `/static/app.js` and `/static/app.css` returned HTTP 200.
- Metadata smoke test — `GET /api/meta` returned HTTP 200 and exposed 7 CV groups.
- ZIP packaging integrity is checked when the release archive is generated.

## Manual browser checks still required on Windows

The build environment did not have a Chromium browser binary available, so a full browser-driven visual test could not be run here. After extracting the ZIP on Windows, verify:

1. Open `START_WINDOWS.bat` and allow it to create `.venv` and install dependencies.
2. Upload a PNG/JPG design and confirm the audit opens.
3. Open Temuan → click `Lihat T#/V#`; confirm the canvas zooms to the selected area and shows the animated focus ring, sparkles, and label.
4. Open `?` → `Tur interaktif`; confirm the rest of the interface darkens while each target is spotlighted.
5. Confirm primary recommendations change according to the uploaded design's findings; unrelated tools remain under the collapsed tool catalogue.
6. Run a suggested tool, compare before/after, and export the result.
