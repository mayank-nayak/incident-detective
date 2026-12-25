# How the shop works

The shop is the thing that breaks. Claude wrote it, but you should be able to explain it. Read the files in this order, about 30 minutes in total, all in `api/src/shop/`.

| File | What it does | Be ready to explain |
|---|---|---|
| `db.py` | Sample data, migrations, and a pool of 5 connections | What happens to the sixth request if a route keeps its connection? |
| `products.py` | The product list and product pages | Which index makes the reviews query fast? |
| `checkout.py` | Takes the stock, charges the customer, settles the order | Why is the payment call outside the database block? What if the shop crashes right after charging? |
| `middleware.py` | Logs and counts every request | What does a request ID let you do that a timestamp does not? |
| `logs.py`, `metrics.py` | One JSON object per line, and a summary of the last minute | Why p95 and not the average? Why count by route and not by address? |
| `traffic.py` | Fake customers | Why must new customers keep arriving when the shop is slow? |

One honest gap: if the shop crashes between charging and marking the order paid, the order stays `pending` although the customer paid. A real shop would send the provider a unique key for each order and check unfinished orders when it restarts.

## Ways to break it

```bash
cd api
uv run python -m incidents.make all
```

This takes about a minute and makes one incident for each fault. Each one runs its own copy of the shop, keeps it healthy for 15 seconds, deploys changes that break it, and watches for 30 more.

| Fault | What customers see | The cause |
|---|---|---|
| `bad_release` | Checkout always fails | A column was renamed, and checkout still reads the old name |
| `missing_index` | Product pages get about ten times slower | The index on reviews was dropped |
| `connection_leak` | Everything works, then everything times out | The product page keeps its connection when a product does not exist |

The faults are real edits to the copy's code, and the diffs come from those edits. Every incident also includes two harmless changes. One of them goes out in the same deploy as the cause, so timing alone cannot give the answer away.

Each incident is saved in `api/runs/` under a random name:

```
runs/3f9a1c20/
  evidence/          everything your agent may read
    logs.jsonl
    metrics.jsonl
    changes.json
  answer.json        only the scoring may read this
```

Your agent's tools must only ever open `evidence/`.
