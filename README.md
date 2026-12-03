# PayLoom Flask store

A plain one-product Flask store using the JavaScript popup (Method 4 in the latest PayLoom guide). The button opens the gateway on your configured account. The default mode is live. The store has no local payment simulator.

## Run on macOS

In Terminal, enter the extracted project directory and run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
open -e .env
```

Set PAYLOOM_PUBLIC_KEY to the gateway key and PAYLOOM_SIGNING_KEY to the matching webhook secret. Keep PAYLOOM_MODE=live for your live gateway. Use PAYLOOM_MODE=test only with both keys from a PayLoom TEST gateway. After saving .env, run:

```sh
set -a
source ./.env
set +a
python app.py
```

Open http://127.0.0.1:5050 for the shop. For a full payment check, access this same app through a public HTTPS store address so PayLoom can deliver its webhook. For example, with ngrok installed and configured, run `ngrok http 5050` in a second terminal and use the HTTPS forwarding URL for the store and gateway settings. For a permanent deployment, serve the WSGI callable app:app behind HTTPS and keep the SQLite database on persistent storage.

## PayLoom dashboard settings

Use a dedicated gateway configured for the notebook's fixed price of ₹10, prepaid UPI, and your merchant UPI ID. Leave dynamic pricing, coupons, unique-paise adjustments, add-ons and COD off for this single-price product. This popup uses the fixed-price gateway setting. If you change PRICE_PAISE in app.py, update the gateway price as well.

Under Edit Settings, replace STORE with the merchant store's public hostname:

| Field | Value |
| --- | --- |
| Allowed domains | STORE |
| Success redirect URL | https://STORE/p/success |
| Cancel redirect URL | https://STORE/p/failed |
| Callback / webhook URL | https://STORE/api/payloom/webhook |

Dashboard and hosted checkout are on payloom.thesuman.in. This store loads the popup SDK from https://payloom.pythonanywhere.com/payment.js. The signing secret stays in the server environment.

## Check it

1. In Webhooks & logs, send a test event. A signed webhook.test_ping returns HTTP 200 and leaves orders unchanged.
2. Open the public store, click Buy now, then Pay with PayLoom. The app opens the actual popup in both live and gateway test modes.
3. After checkout, inspect the status page. A UTR submission shows review. Refresh after approval arrives to see payment successful and the PayLoom reference. Rejection and expiry show their own results. Closing checkout can show cancellation before PayLoom has finished processing.
4. If the order stays pending, look for the webhook delivery in PayLoom. A 401 indicates a signature mismatch, 404 indicates an unknown order or route, and 422 indicates a mismatch such as environment, amount, or currency. Verify the public webhook URL reaches the same store database that created the order.

## Code map

- app.py: creates orders and saves the price in paise. Each Buy form has its own order ID, reused if the same form is submitted twice. The webhook verifies the raw-body HMAC-SHA256 signature from the guide and records the event ID and order update together. A verified, full-amount approved payment marks the order paid. Confirmed provider payments also require fulfilment_authorized. Separate test/live databases keep their orders apart.
- templates/shop.html and checkout.html: the buying and checkout pages.
- static/checkout.js: opens PaymentGateway.pay and navigates after onPaid / onCancel. Callback and redirect values do not change payment state.
- templates/result.html: the shared template behind /p/success and /p/failed. It displays the verified database state even when a delayed approval arrives after cancellation.
- static/style.css: basic layout and spacing.
