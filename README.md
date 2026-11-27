# Legal OSINT — Consent Tracker server

This companion service is required for shareable links. The Android app alone cannot receive visits from the public internet. Deploy this service on a server with a domain and HTTPS.

## Setup

1. Install Python 3.10+.
2. In this folder run `python -m venv .venv` and activate it.
3. Run `pip install -r requirements.txt`.
4. Set `TRACKER_ADMIN_KEY` to a long random secret and `PUBLIC_BASE_URL` to your public HTTPS URL.
5. Run behind a trusted HTTPS reverse proxy, using `waitress-serve --host=127.0.0.1 --port=8080 app:app`.
6. In the Android app, enter the HTTPS URL and the same admin key, then create a link.

Do not expose Flask's development server directly to the internet. Back up and protect `tracker.sqlite3` and `private_photos/`. Restrict server access, rotate the admin key if exposed, and set a retention/deletion policy appropriate to your use.

## Consent behavior

- Opening the link only displays the notice; it does not log the visitor.
- A visit is recorded only after the visitor checks the technical-data consent box and submits it. The server stores IP, timestamp, and browser/device User-Agent.
- Camera access is a separate, optional action. The visitor must check a separate photo consent box, click the camera button, grant the browser's camera permission, then click the explicit capture/send button.
- No photo is taken or uploaded automatically. No geolocation permission or GPS coordinates are requested.

## API

- `POST /api/links` with `X-Admin-Key` and JSON `{"label":"..."}` creates a link.
- `GET /api/visits` with `X-Admin-Key` returns up to 300 latest consented visits.
- `GET /api/photos/<visit_id>` with `X-Admin-Key` downloads a photo, if one was voluntarily submitted.
- `GET /health` is a basic health check.

The admin API key is sent over HTTPS from the Android app. Use a dedicated private deployment and never share the key. This starter server is intended for personal testing; add stronger account authentication, audit logging, backup, and deletion controls before production use.
