# Flask + MongoDB Contact App

Features:
- User registration, login, logout.
- Forgot/reset password via email token.
- Create/update contact with fields: mobile, email, address, registration number.
- Search contact by registration number.
- HTML5 WebSocket echo demo.

## Setup (Windows)

1. Python 3.10+ installed and MongoDB running locally (or Atlas URI).
2. Open a terminal in the project folder.
3. Create a virtual env and install deps:
```
python -m venv .venv
. .venv\Scripts\activate
pip install -r requirements.txt
```
4. Copy env template and fill values:
```
copy .env.example .env
```
Edit `.env`:
- `MONGO_URI=mongodb://localhost:27017` (or Atlas)
- `MONGO_DB=contact_app`
- `SECRET_KEY` and `SECURITY_PASSWORD_SALT` to random values
- SMTP: `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`
  - For Gmail, enable 2FA and create an App Password

## Running the app

- HTTP only (Flask dev server):
```
python app.py
```
Visit http://localhost:5000

- WebSocket support (use an ASGI server like Hypercorn):
```
hypercorn app:app -b 0.0.0.0:5000 --reload
```
Then visit http://localhost:5000/websocket-demo

## Notes
- Reset links expire in 1 hour.
- Contacts are upserted by `registration_number`.
- Collections used: `users`, `contacts` in `MONGO_DB`.
