import asyncio
import datetime
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import plaid
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from plaid.model.country_code import CountryCode
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.products import Products
from sqlalchemy import select

from backend_helper import get_plaid_client, locked_sync, get_account_names, sync_state
from database import Item, Session, Transaction, create_tables


logger = logging.getLogger("uvicorn.error")


def _sync_interval_seconds() -> float:
    load_dotenv()
    try:
        minutes = float(os.getenv("SYNC_INTERVAL_MINUTES", "360"))
    except ValueError:
        minutes = 360.0
    return max(minutes, 1.0) * 60


def _sync_once() -> None:
    with Session() as session:
        item = session.get(Item, 1)
        access_token = item.access_token if item else None
    if not access_token:
        return
    added = locked_sync(access_token)
    logger.info("Background sync finished: %d added/modified.", added)


async def sync_loop() -> None:
    """Sync at startup, then every SYNC_INTERVAL_MINUTES. Never lets an error end the loop."""
    interval = _sync_interval_seconds()
    while True:
        try:
            await asyncio.to_thread(_sync_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Background sync failed; will retry in %.0f minutes.", interval / 60)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    create_tables()
    with Session() as session:
        with session.begin():
            if session.get(Item, 1) is None:
                session.add(Item(id=1))
    task = asyncio.create_task(sync_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(lifespan=lifespan)


class TransactionResponse(BaseModel):
    id: str
    date: datetime.date
    merchant: str
    category: str
    amount: float
    pending: bool
    account: str
    
class TransactionsResponse(BaseModel):
    transactions: list[TransactionResponse]
    count: int


class LinkTokenResponse(BaseModel):
    link_token: str


class PublicTokenRequest(BaseModel):
    public_token: str


class ConnectionResponse(BaseModel):
    connected: bool
    transactions_added: int


class LinkStatusResponse(BaseModel):
    connected: bool


@app.get("/api/link_status", response_model=LinkStatusResponse)
def link_status():
    with Session() as session:
        item = session.get(Item, 1)
        return LinkStatusResponse(connected=bool(item and item.access_token))


@app.post("/api/create_link_token", response_model=LinkTokenResponse)
def create_link_token():
    try:
        client = get_plaid_client()
        request = LinkTokenCreateRequest(
            client_name="Personal Fintech",
            language="en",
            country_codes=[CountryCode("US")],
            user=LinkTokenCreateRequestUser(
                client_user_id="personal-fintech-local-user"
            ),
            products=[Products("transactions")],
        )
        redirect_uri = os.getenv("PLAID_REDIRECT_URI")
        if redirect_uri:
            request = LinkTokenCreateRequest(
                client_name="Personal Fintech",
                language="en",
                country_codes=[CountryCode("US")],
                user=LinkTokenCreateRequestUser(
                    client_user_id="personal-fintech-local-user"
                ),
                products=[Products("transactions")],
                redirect_uri=redirect_uri,
            )
        response = client.link_token_create(request)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500, detail="Plaid credentials or environment are not configured."
        ) from exc
    except plaid.ApiException as exc:
        raise HTTPException(
            status_code=502, detail="Plaid could not create a Link token."
        ) from exc

    return LinkTokenResponse(link_token=response["link_token"])


@app.post("/api/exchange_public_token", response_model=ConnectionResponse)
def exchange_public_token(payload: PublicTokenRequest):
    try:
        response = get_plaid_client().item_public_token_exchange(
            ItemPublicTokenExchangeRequest(public_token=payload.public_token)
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500, detail="Plaid credentials or environment are not configured."
        ) from exc
    except plaid.ApiException as exc:
        raise HTTPException(
            status_code=502, detail="Plaid could not exchange the public token."
        ) from exc

    access_token = response["access_token"]
    with Session() as session:
        with session.begin():
            item = session.get(Item, 1)
            if item is None:
                item = Item(id=1)
                session.add(item)
            item.access_token = access_token
            item.cursor = None

    try:
        transactions_added = locked_sync(access_token)
    except plaid.ApiException as exc:
        raise HTTPException(
            status_code=502,
            detail="The bank was linked, but the initial transaction sync failed.",
        ) from exc

    return ConnectionResponse(connected=True, transactions_added=transactions_added)


class SyncStatusResponse(BaseModel):
    last_synced: str | None
    error: str | None


@app.get("/api/sync_status", response_model=SyncStatusResponse)
def sync_status():
    return SyncStatusResponse(
        last_synced=sync_state["last_synced"], error=sync_state["error"]
    )


@app.post("/api/sync_transactions", response_model=ConnectionResponse)
def sync_transactions():
    with Session() as session:
        item = session.get(Item, 1)
        access_token = item.access_token if item else None
    if not access_token:
        raise HTTPException(status_code=400, detail="No bank is connected.")

    try:
        transactions_added = locked_sync(access_token)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500, detail="Plaid credentials or environment are not configured."
        ) from exc
    except plaid.ApiException as exc:
        raise HTTPException(
            status_code=502, detail="Plaid could not sync transactions."
        ) from exc

    return ConnectionResponse(connected=True, transactions_added=transactions_added)


@app.get("/api/retrieve_transactions", response_model=TransactionsResponse)
def retrieve_transactions():
    with Session() as session:
        item = session.get(Item, 1)
        names = get_account_names(item.access_token) if item and item.access_token else {}
        transactions = session.scalars(
            select(Transaction).where(
                Transaction.category.notin_(["TRANSFER_IN", "TRANSFER_OUT"])
            )
        ).all()
        return {
            "transactions": [
                {
                    "id": t.transaction_id,
                    "date": t.date or datetime.date.today(),
                    "merchant": t.merchant_name or "Unknown",
                    "amount": -float(t.amount),  # Plaid: outflow > 0; app: outflow < 0
                    "category": t.category or "UNKNOWN",
                    "pending": t.pending,
                    "account": names.get(t.account_id or "", "Account"),
                }
                for t in transactions
            ],
            "count": len(transactions),
        }


# Serve the built frontend in production. Mounted last so /api routes win.
# Skipped in dev (no dist/), where Vite serves the UI and proxies /api.
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend_test" / "dist"
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
