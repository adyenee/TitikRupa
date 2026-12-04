# Cloud Deployment Notes
- Source ZIP label: `TitikRupa_2.2_Integrated (2).zip`.
- Internal build marker: TitikRupa 2.4 Studio Tour.
- `.venv` Windows and legacy Streamlit/reference lecture files excluded from deployment archive.
- Frontend served from `public/`; backend from `server.py`.
- `CORS_ALLOW_ORIGINS` configures cross-origin access.
- `MAX_UPLOAD_MB`, `MAX_PAGES`, `MAX_SESSIONS` are environment-configurable.
- Existing pytest suite previously recorded 31 passing tests for source build 2.4. Re-run before publishing.
- No live deploy is performed by this package; user accounts are required.
- Session store remains process-local RAM and can be lost on restart/sleep.
