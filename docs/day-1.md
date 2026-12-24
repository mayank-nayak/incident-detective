# Day 1: a healthy shop on a public link

By the end, a public link shows a small shop that is running, with fake customers using it. You write five parts. Everything around them is already in place.

Run the checks for one part at a time, from `api/`:

```bash
uv run pytest tests/test_1_products.py
```

Keep the app running in a second terminal and watch http://localhost:8000 fill in as you go. http://localhost:8000/docs lets you try each route by hand.

```bash
uv run python -m shop.run --reload
```

If checkout or product code crashes and you want the full error, it is in that second terminal.

## What is already there

| File | What it does |
|---|---|
| `main.py` | Builds the app and connects your parts to it |
| `db.py`, `schema.sql` | The database, sample data, and a pool of 5 connections |
| `payment_provider.py` | A fake outside payment company, run as a separate program |
| `settings.py` | Values that can differ between two copies of the shop |
| `run.py` | Starts the provider, the shop and the traffic together |
| `static/index.html` | The status page |

Read `db.py` and `main.py` first, about 10 minutes. The rest can wait.

Three rules for the whole day, because day 2 runs several copies of the shop side by side and day 3 has an agent reading what they write:

- Get everything from `request.app.state` (`pool`, `log`, `metrics`, `settings`). Do not create globals.
- Write database routes with `def`, not `async def`. SQLite calls block, and FastAPI runs `def` routes in threads so one slow query does not freeze the whole shop.
- Name things by what they do. The agent must never find a hint such as `fault` or `broken` in a log or a file name.

## Part 0: first deploy (30 minutes)

Deploy before writing anything. If it fails now, you know your code is not the cause.

1. Commit the starting point and put it on GitHub. A public repository suits a resume project.
2. Create an account at [railway.com](https://railway.com) and a new project, choosing to deploy from your GitHub repository. Railway finds the `Dockerfile` by itself.
3. In the service's Settings, set the healthcheck path to `/health`. Under Networking, choose Generate Domain. If it asks for a port, use the one in the deploy log line `Uvicorn running on`.
4. Open the link. The page should load and say that the parts are not written yet.

Railway gives new accounts a one-time $5 credit, so day 1 can start on that. Move to the $5 Hobby plan before you share the link, and set a usage limit on the workspace's Usage page. The hard limit takes the app offline when reached.

Railway's older guides use a `railway.json` file. It is deprecated and stops working on January 1, 2027, so set these options in the dashboard.

## Part 1: products (`products.py`)

- `GET /products` returns a list of `id`, `name` and `price_cents`.
- `GET /products/{product_id}` returns `id`, `name`, `description`, `price_cents`, `stock`, and `reviews`: the 5 newest, each with `rating`, `body` and `created_at`.
- An unknown product returns 404.

Steps:

1. Borrow a connection with `with request.app.state.pool.connection() as conn:`. Rows can be turned into dictionaries with `dict(row)`.
2. Pass values with `?` placeholders. Never build SQL out of strings.
3. Let the database do the sorting and limiting.

Then run `EXPLAIN QUERY PLAN` on your reviews query and find `idx_reviews_product` in the output. On day 2 a fault removes that index.

**Be ready to explain:** why does the `with` block matter? What would happen on the sixth request if a route kept its connection?

## Part 2: checkout (`checkout.py`)

`POST /checkout` takes:

```json
{"items": [{"product_id": 1, "quantity": 2}]}
```

It returns 201 with `order_id`, `total_cents` and `"status": "paid"`.

| Problem | Status | What must be true afterwards |
|---|---|---|
| No items, or a quantity below 1 | 422 | Nothing changed |
| Unknown product | 404 | Nothing changed |
| Not enough stock | 409 | Nothing changed, even for other items in the cart |
| Payment fails for any reason | 502 | Order is `failed` and the stock is back |

Steps:

1. Describe the input with Pydantic models. They can produce every 422 for you.
2. In one database block: take the stock, then save the order as `pending` with its items. Prices come from the database, never from the visitor.
3. After that block ends, send `POST {payment_url}/charges` with `order_id` and `amount_cents`, using `httpx` and a timeout of about 3 seconds. The address is in `request.app.state.settings`.
4. In a second block, mark the order `paid`, or mark it `failed` and return the stock.

Two traps:

- Reading the stock and then lowering it lets two customers buy the last item. Look at `UPDATE ... WHERE id = ? AND stock >= ?` and `rowcount`.
- An error answer from the provider is not an exception in `httpx` unless you ask for one with `raise_for_status()`.

**Be ready to explain:** why must the payment call happen outside the database block? What happens if the shop crashes between steps 3 and 4?

## Part 3: structured logs (`logs.py`, `middleware.py`, one line in `checkout.py`)

Every request writes one line of JSON. This is what the agent will search on day 3. Wrapped here for reading:

```json
{"ts": "2026-12-24T10:15:02.114+00:00", "level": "info", "event": "request",
 "request_id": "a1b2c3", "method": "GET", "path": "/products/3",
 "route": "/products/{product_id}", "status": 200, "duration_ms": 4.2}
```

Steps:

1. `EventLog.write` adds a UTC time, appends one line to `self.path`, and prints the same line. Several threads call it at once, so guard it with a lock.
2. In `observe_request`, make a request ID, store it in `request.state.request_id`, time the request, and return the ID in the `x-request-id` header.
3. The matched route is in `request.scope.get("route")` after `call_next` returns. It is missing when nothing matched, so use `"unmatched"`.
4. If the route crashes, `call_next` raises. Log the line with level `error`, status 500 and an `error` field holding the exception's type and message, then raise it again.
5. Skip `/health`, `/metrics` and `/`. They would bury the useful lines.
6. When a payment fails, checkout also writes a `payment_failed` event at level `error` with `request_id`, `order_id`, `payment_url` and `error`.

Step 6 matters more than it looks. A wrong payment address and a provider outage both show up as 502, and this line is where they start to differ.

**Be ready to explain:** what does the request ID let you do that a timestamp does not?

## Part 4: metrics (`metrics.py`, one line in `middleware.py`)

`snapshot()` summarises the last 60 seconds:

```json
{"window_seconds": 60, "requests": 180, "errors": 2, "error_rate": 0.011,
 "latency_ms": {"p50": 3.1, "p95": 61.0},
 "routes": {"GET /products": {"requests": 60, "errors": 0, "error_rate": 0,
                              "latency_ms": {"p50": 1.2, "p95": 2.5}}}}
```

Steps:

1. Give `Metrics` an `__init__` that holds recent requests in a `deque` with a maximum length, plus a lock. Store the time (`time.monotonic()`), route, status and duration of each one. Keep these raw records, because day 3 needs to compare "before" with "now".
2. Write one function that summarises a list of records, then use it for the total and for each route.
3. An error is a status of 500 or above. A 404 is the visitor's mistake, not the shop's.
4. With no requests, every number is 0 and `routes` is empty.
5. Call `record` from the middleware. The route name is the method and route together, such as `GET /products/{product_id}`, or just `unmatched`.

**Be ready to explain:** why p95 and not the average? Why group by route and not by the address visitors typed?

## Part 5: fake traffic (`traffic.py`)

Steps:

1. Loop until `stop` is set. Fetch the product list, then mostly view products, and buy something about 1 time in 7.
2. Use the product IDs from the list. Do not assume they are 1 to 20.
3. Wait about `1 / rps` seconds between requests, varied a little. Waiting on `stop` with a timeout ends faster than `asyncio.sleep`.
4. Keep going when the shop returns errors or refuses connections. Broken shops are the whole point, and the customers must still be there.

After this part, the status page should turn to "Healthy" within a few seconds.

**Be ready to explain:** with one loop, what happens to the request rate when the shop gets slow? Is that how real customers behave?

## Finish

```bash
uv run pytest
uv run ruff check .
```

Then push, and Railway deploys again. Day 1 is done when all 28 checks pass and the public link says "Healthy".

Ask for a review after any part, or once at the end. If time runs short, finish parts 1 to 3 and 5 first. The status page needs part 4 before it can say "Healthy".

## What Verity is good for later

Nothing from Verity is needed today. Its API has only `/health` and `/version`, so just the project layout was carried over. On day 5, two of its components are worth adapting:

- `StepTimeline.tsx` already lists an agent's steps with times and tool names.
- `VerdictCard.tsx` already shows a conclusion, a confidence bar and its sources. Your report needs the same shape, with log lines and code changes as the sources.
