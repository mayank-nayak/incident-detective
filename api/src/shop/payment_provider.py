"""A stand-in for an outside payment company, run as its own process.

The shop must treat it like a stranger's server: it is only reachable over HTTP,
it can be slow, and it can be down.
"""

import asyncio
import uuid

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Fake payment provider")


class Charge(BaseModel):
    order_id: int
    amount_cents: int = Field(gt=0)


@app.post("/charges", status_code=201)
async def create_charge(charge: Charge) -> dict[str, str]:
    await asyncio.sleep(0.05)
    return {"charge_id": f"ch_{uuid.uuid4().hex[:12]}", "status": "succeeded"}
