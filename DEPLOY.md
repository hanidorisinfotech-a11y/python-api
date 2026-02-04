# Deploying the Flask API

This app exposes `GET /analyze-stock`.

## Prerequisites
- Python 3.10+ on the server
- Outbound internet to reach the upstream API
- Inbound access on the port you choose (e.g., 5000)

## Setup
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
# Linux/macOS
source .venv/bin/activate
pip install -r requirements.txt
```

## Run in production
### Windows (Waitress)
```bash
.venv\Scripts\activate
waitress-serve --host 0.0.0.0 --port 5000 app:app
```

### Linux/macOS (Gunicorn)
```bash
source .venv/bin/activate
pip install gunicorn
gunicorn -b 0.0.0.0:5000 app:app
```

## Verify
From another machine:
```bash
curl http://<server-ip>:5000/analyze-stock
```

## Notes
- Do **not** use Flask’s built-in dev server in production.
- Keep `debug` off; the commands above ignore the `debug=True` in app.py.
- If you want a public port other than 5000, change `--port` accordingly and open it in your firewall/security group.
