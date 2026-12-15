# Pennine Demo Bank (practice app)

A small fictional bank for QA practice. Not a real service.

## Run it (Windows)

```
cd C:\Users\pejup\playwrite-learn
venv\Scripts\activate
pip install flask
cd demo-bank
python app.py
```

Open http://127.0.0.1:5000 in the browser. Keep this terminal open while you test.
Open a second terminal for pytest.

## Test users

| Username | Password | Accounts |
|---|---|---|
| john | demo123 | Current 10000001 (£1,000.00), Savings 10000002 (£5,000.00) |
| mary | test123 | Current 20000001 (£250.50) |

## Web pages

- /login, /register, /logout
- /accounts – Accounts Overview
- /transfer – Transfer Funds
- /history/<account_id> – Transaction History

Every element you need has a `data-test` attribute.

## API

| Method | URL | Notes |
|---|---|---|
| POST | /api/login | body `{"username": "john", "password": "demo123"}` → returns `token` |
| GET | /api/accounts | header `X-Token: <token>` |
| GET | /api/accounts/<id>/transactions | header `X-Token` |
| POST | /api/transfer | header `X-Token`, body `{"from_account_id": 1, "to_account_id": 2, "amount": 50}` |
| POST | /api/reset | puts all data back to the start (use before tests) |

## Database

SQLite file `bank.db` in this folder. Tables: `customers`, `accounts`, `transactions`.
Money is stored in pence (`balance_pence`, `amount_pence`).
