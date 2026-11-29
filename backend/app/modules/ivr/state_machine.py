import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.errors import AppError
from app.db import collections
from app.modules.allocation.models import Allocation, AllocationRun, AllocationRunStatus
from app.modules.allocation.service import approve_allocation_run
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auth.service import authenticate_pin_user, record_audit_event
from app.modules.ivr.input_parser import parse_dtmf_digits
from app.modules.ivr.models import IvrSession
from app.modules.ivr.prompts import build_prompt_payload
from app.modules.listings.deadline_policy import UrgencyOption, compute_deadline_schedule
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.listings.schemas import CreateListingRequest, UpdateListingRequest
from app.modules.listings.service import (
    cancel_uncommitted_inventory,
    create_produce_listing,
    list_active_crops,
    update_produce_listing,
)
from app.modules.orders.models import Order, OrderStatus
from app.modules.users.models import FarmerProfile, User
from app.shared.time import IST_TIMEZONE, utc_now

MAX_RETRIES = 3
SESSION_TTL_MINUTES = 15

URGENCY_KEYPAD_MAP: dict[int, UrgencyOption] = {
    1: "WITHIN_2H",
    2: "WITHIN_6H",
    3: "WITHIN_12H",
    4: "WITHIN_24H",
}

# Authoritative keypad mapping matching recorded Telugu static audio menu:
# 1 = Tomato, 2 = Onion, 3 = Brinjal
IVR_CROP_KEYPAD_CODES: dict[int, str] = {
    1: "TOMATO",
    2: "ONION",
    3: "BRINJAL",
}


async def _ordered_ivr_crops(db: AsyncDatabase[dict[str, Any]]) -> list[Any]:
    crops = await list_active_crops(db)
    by_code = {c.code.upper(): c for c in crops}
    ordered = [
        by_code[code]
        for _idx, code in sorted(IVR_CROP_KEYPAD_CODES.items())
        if code in by_code
    ]
    reserved = set(IVR_CROP_KEYPAD_CODES.values())
    ordered.extend(c for c in crops if c.code.upper() not in reserved)
    return ordered


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _format_ist_short(dt: datetime) -> str:
    return _ensure_utc(dt).astimezone(IST_TIMEZONE).strftime("%d %b %I:%M %p IST")


def _paise_to_inr_value(paise: int) -> int | float:
    return paise // 100 if paise % 100 == 0 else round(paise / 100, 2)


def _grams_to_kg_value(grams: int) -> int | float:
    return grams // 1000 if grams % 1000 == 0 else round(grams / 1000, 2)


def _remaining_minutes(deadline_at: datetime, now: datetime) -> int:
    return max(0, int((_ensure_utc(deadline_at) - now).total_seconds() // 60))


async def _crops_by_id(
    db: AsyncDatabase[dict[str, Any]], crop_ids: list[str]
) -> dict[str, CropCatalog]:
    if not crop_ids:
        return {}
    crop_docs = await db[collections.CROP_CATALOG].find(
        {"_id": {"$in": list(set(crop_ids))}}
    ).to_list(length=len(set(crop_ids)))
    return {
        str(c.id): c for d in crop_docs if (c := CropCatalog.from_mongo(d)) is not None
    }


async def _build_auction_status_prompt(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing: ProduceListing,
    now: datetime,
    lang: str,
) -> dict[str, Any]:
    crop_doc = await db[collections.CROP_CATALOG].find_one({"_id": str(listing.crop_id)})
    crop = CropCatalog.from_mongo(crop_doc)
    auction_doc = await db[collections.AUCTIONS].find_one({"listing_id": str(listing.id)})
    auction = Auction.from_mongo(auction_doc)
    order_doc = await db[collections.ORDERS].find_one(
        {"listing_id": str(listing.id)}, sort=[("updated_at", DESCENDING)]
    )
    order_status: str | None = None
    order_qty_kg: int | float = 0
    order_note = ""
    if order_doc is not None:
        order_status = str(order_doc.get("status", ""))
        order_qty_kg = _grams_to_kg_value(int(order_doc.get("quantity_grams", 0)))
        rec_note = " (Recovery)" if order_doc.get("recovered_from_order_id") else ""
        order_note = f"; Order: {order_status} {order_qty_kg} kg{rec_note}"

    avail_kg = _grams_to_kg_value(listing.available_quantity_grams)
    committed_kg = _grams_to_kg_value(
        listing.reserved_quantity_grams + listing.collected_quantity_grams
    )
    floor_inr = _paise_to_inr_value(listing.floor_price_paise_per_kg)
    rem_mins = _remaining_minutes(listing.spoilage_deadline_at, now)
    auction_status = auction.status.value if auction else listing.status.value
    summary = f"{listing.status.value}, {avail_kg} kg, Rs {floor_inr}/kg{order_note}"
    return build_prompt_payload(
        prompt_key="AUCTION_STATUS",
        language=lang,
        params={
            "summary": summary,
            "crop_code": crop.code if crop else "",
            "available_kg": avail_kg,
            "committed_kg": committed_kg,
            "floor_price_inr": floor_inr,
            "auction_status": auction_status,
            "order_status": order_status,
            "order_qty_kg": order_qty_kg,
            "remaining_minutes": rem_mins,
        },
        dynamic_numbers=[int(round(avail_kg)), int(round(floor_inr))],
    )


async def _classify_farmer_account_status(
    db: AsyncDatabase[dict[str, Any]],
    *,
    farmer_id: uuid.UUID,
    now: datetime,
) -> str:
    """Deterministic account-level actionable status priority for simplified Option 2 IVR.

    Priority order:
    1. APPROVAL_PENDING: valid unapproved SOLVED AllocationRun on non-expired listing.
    2. PARTIALLY_ALLOCATED / PRODUCE_ALLOCATED: confirmed (or partially collected) order,
       including recovery orders; PARTIALLY_ALLOCATED if remaining uncommitted qty > 0.
    3. PRODUCE_ACTIVE: non-expired ACTIVE listing available for buyers.
    4. PRODUCE_COMPLETED: completed order/listing when no active/pending/allocated items exist.
    5. NO_ACTIVE_LISTING: fallback (cancelled/expired listings are never reported active).
    """
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"farmer_id": str(farmer_id)}
    ).to_list(length=100)
    listings = [x for d in listing_docs if (x := ProduceListing.from_mongo(d)) is not None]
    if not listings:
        return "NO_ACTIVE_LISTING"

    listings_by_id = {str(x.id): x for x in listings}
    non_expired = [
        x
        for x in listings
        if x.status not in {ListingStatus.CANCELLED, ListingStatus.EXPIRED}
        and _ensure_utc(x.spoilage_deadline_at) > now
    ]
    non_expired_ids = [str(x.id) for x in non_expired]

    # 1. Valid approval pending (exclude expired listings or cancelled auctions)
    if non_expired_ids:
        auction_docs = await db[collections.AUCTIONS].find(
            {
                "listing_id": {"$in": non_expired_ids},
                "status": {"$ne": AuctionStatus.CANCELLED.value},
            }
        ).to_list(length=100)
        auction_ids = [str(a.id) for d in auction_docs if (a := Auction.from_mongo(d)) is not None]
        if auction_ids:
            pending_run = await db[collections.ALLOCATION_RUNS].find_one(
                {
                    "auction_id": {"$in": auction_ids},
                    "status": AllocationRunStatus.SOLVED.value,
                    "is_approved": False,
                    "gross_revenue_paise": {"$gt": 0},
                }
            )
            if pending_run is not None:
                return "APPROVAL_PENDING"

    # 2. Confirmed orders awaiting collection (including recovery orders & in-transit)
    order_docs = await db[collections.ORDERS].find(
        {"listing_id": {"$in": list(listings_by_id.keys())}}
    ).to_list(length=200)
    orders = [o for d in order_docs if (o := Order.from_mongo(d)) is not None]

    confirmed_orders = [
        o
        for o in orders
        if o.status in {OrderStatus.CONFIRMED, OrderStatus.IN_TRANSIT}
        and (lst := listings_by_id.get(str(o.listing_id))) is not None
        and lst.status != ListingStatus.CANCELLED
    ]
    if confirmed_orders:
        has_remaining_available = any(
            x.available_quantity_grams > 0
            and x.status in {ListingStatus.ACTIVE, ListingStatus.PARTIALLY_ALLOCATED}
            and _ensure_utc(x.spoilage_deadline_at) > now
            for x in non_expired
        )
        return "PARTIALLY_ALLOCATED" if has_remaining_available else "PRODUCE_ALLOCATED"

    # 3. Active or partially-committed available produce
    for x in non_expired:
        if x.available_quantity_grams > 0 and x.status == ListingStatus.PARTIALLY_ALLOCATED:
            return "PARTIALLY_ALLOCATED"
    for x in non_expired:
        if x.available_quantity_grams > 0 and x.status == ListingStatus.ACTIVE:
            return "PRODUCE_ACTIVE"

    # 4. Recently completed collection (only when no active/pending/allocated items exist)
    if any(o.status == OrderStatus.COLLECTED for o in orders) or any(
        x.status == ListingStatus.COMPLETED for x in listings
    ):
        return "PRODUCE_COMPLETED"

    return "NO_ACTIVE_LISTING"


async def _save_ivr_session(
    db: AsyncDatabase[dict[str, Any]], session: IvrSession, *, upsert: bool = True
) -> None:
    await db[collections.IVR_SESSIONS].update_one(
        {"_id": str(session.id)},
        {
            "$set": {
                "user_id": str(session.user_id) if session.user_id else None,
                "last_webhook_id": session.last_webhook_id,
                "session_state": session.session_state,
                "language": session.language,
                "retry_count": session.retry_count,
                "draft_json": session.draft_json,
                "last_activity_at": session.last_activity_at,
                "expires_at": session.expires_at,
                "ended_at": session.ended_at,
            },
            "$setOnInsert": {
                "caller_phone": session.caller_phone,
                "provider": session.provider,
                "external_call_id": session.external_call_id,
                "started_at": session.started_at,
            },
        },
        upsert=upsert,
    )


async def _prompt_for_state(
    db: AsyncDatabase[dict[str, Any]], session: IvrSession
) -> dict[str, Any]:
    state = session.session_state
    lang = session.language
    draft = dict(session.draft_json)

    if state == "SELL_SELECT_CROP":
        crops = await _ordered_ivr_crops(db)
        options_str = ", ".join(
            f"{idx + 1} {c.name_te if lang.startswith('te') else c.name_en}"
            for idx, c in enumerate(crops[:9])
        )
        return build_prompt_payload(
            prompt_key="SELL_SELECT_CROP",
            language=lang,
            params={"crop_options": options_str},
        )

    if state == "SELL_CONFIRM":
        return build_prompt_payload(
            prompt_key="SELL_CONFIRM",
            language=lang,
            params={
                "crop_code": draft.get("crop_code", ""),
                "crop_name": draft.get("crop_name", ""),
                "quantity_kg": draft.get("quantity_kg", 0),
                "price_inr": draft.get("price_inr", 0),
                "deadline_ist": draft.get("deadline_ist", ""),
                "remaining_minutes": draft.get("remaining_minutes"),
            },
            dynamic_numbers=[
                int(draft.get("quantity_kg", 0)),
                int(draft.get("price_inr", 0)),
            ],
        )

    if state == "OFFER_APPROVAL":
        return build_prompt_payload(
            prompt_key="OFFER_APPROVAL",
            language=lang,
            params={
                "crop_code": draft.get("offer_crop_code", ""),
                "crop_name": draft.get("offer_crop_name", ""),
                "qty_kg": draft.get("offer_qty_kg", 0),
                "gross_inr": draft.get("offer_gross_inr", 0),
                "transport_inr": draft.get("offer_transport_inr", 0),
                "net_inr": draft.get("offer_net_inr", 0),
                "deadline_ist": draft.get("offer_deadline_ist", ""),
                "remaining_minutes": draft.get("offer_remaining_minutes"),
            },
            dynamic_numbers=[
                int(draft.get("offer_qty_kg", 0)),
                int(draft.get("offer_net_inr", 0)),
            ],
        )

    if state in {
        "STATUS_SELECT_LISTING",
        "OFFER_SELECT",
        "PRICE_SELECT_LISTING",
        "CANCEL_SELECT_LISTING",
    }:
        return build_prompt_payload(
            prompt_key=state,
            language=lang,
            params={
                "options": draft.get("select_options_text", ""),
                "options_items": draft.get("select_options_items") or [],
            },
        )

    if state == "PRICE_CONFIRM":
        price_inr = int(draft.get("new_price_inr", 0))
        return build_prompt_payload(
            prompt_key="PRICE_CONFIRM",
            language=lang,
            params={
                "crop_code": draft.get("edit_crop_code", ""),
                "existing_price_inr": draft.get("existing_price_inr"),
                "price_inr": price_inr,
            },
            dynamic_numbers=[price_inr],
        )

    if state == "CANCEL_CONFIRM":
        return build_prompt_payload(
            prompt_key="CANCEL_CONFIRM",
            language=lang,
            params={
                "crop_code": draft.get("cancel_crop_code", ""),
                "uncommitted_kg": draft.get("cancel_uncommitted_kg", 0),
            },
        )

    return build_prompt_payload(prompt_key=state, language=lang)


async def start_or_resume_session(
    db: AsyncDatabase[dict[str, Any]],
    *,
    caller_phone: str,
    language: str = "te",
    provider: str = "BROWSER_SIMULATOR",
    external_call_id: str | None = None,
    authenticated_user: User | None = None,
    defer_persist: bool = False,
) -> tuple[IvrSession, dict[str, Any]]:
    """Start a new IVR session or resume an interrupted non-expired session."""
    now = utc_now()
    if external_call_id:
        existing_doc = await db[collections.IVR_SESSIONS].find_one(
            {"external_call_id": external_call_id, "ended_at": None}
        )
        existing = IvrSession.from_mongo(existing_doc)
        if existing is not None:
            if existing.expires_at and _ensure_utc(existing.expires_at) > now:
                existing.last_activity_at = now
                if not defer_persist:
                    await _save_ivr_session(db, existing, upsert=False)
                return existing, await _prompt_for_state(db, existing)

    initial_state = "MAIN_MENU" if authenticated_user is not None else "AUTH_PIN"
    session = IvrSession(
        user_id=authenticated_user.id if authenticated_user else None,
        caller_phone=caller_phone,
        provider=provider,
        external_call_id=external_call_id,
        session_state=initial_state,
        language=language,
        retry_count=0,
        draft_json={},
        started_at=now,
        last_activity_at=now,
        expires_at=now + timedelta(minutes=SESSION_TTL_MINUTES),
    )
    if not defer_persist:
        await db[collections.IVR_SESSIONS].insert_one(session.to_mongo())
    return session, await _prompt_for_state(db, session)


async def _process_dtmf_step_inner(
    db: AsyncDatabase[dict[str, Any]],
    *,
    session_id: uuid.UUID,
    raw_digits: str,
    settings: Settings,
    webhook_id: str | None = None,
    ip_address: str | None = None,
    session: IvrSession | None = None,
) -> tuple[IvrSession, dict[str, Any]]:
    """Advance the IVR state machine by one keypad input, delegating to core services."""
    if session is None:
        session_doc = await db[collections.IVR_SESSIONS].find_one({"_id": str(session_id)})
        session = IvrSession.from_mongo(session_doc)
    if session is None:
        raise AppError(
            code="ivr_session_not_found",
            message="IVR session not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if webhook_id and session.last_webhook_id == webhook_id:
        last_prompt = session.draft_json.get("last_prompt")
        if isinstance(last_prompt, dict) and last_prompt.get("prompt_key"):
            return session, last_prompt
        return session, await _prompt_for_state(db, session)

    now = utc_now()
    if session.expires_at and _ensure_utc(session.expires_at) <= now:
        session.session_state = "EXPIRED"
        session.ended_at = now
        await _save_ivr_session(db, session)
        return session, build_prompt_payload(
            prompt_key="SESSION_EXPIRED", language=session.language
        )

    parsed = parse_dtmf_digits(raw_digits)
    draft = dict(session.draft_json)
    state = session.session_state
    lang = session.language

    if webhook_id:
        session.last_webhook_id = webhook_id
    session.last_activity_at = now
    session.expires_at = now + timedelta(minutes=SESSION_TTL_MINUTES)

    async def _invalid_retry(
        current_prompt: dict[str, Any],
    ) -> tuple[IvrSession, dict[str, Any]]:
        session.retry_count += 1
        if session.retry_count >= MAX_RETRIES:
            session.session_state = "HELP"
            session.ended_at = now
            await _save_ivr_session(db, session)
            return session, build_prompt_payload(prompt_key="HELP", language=lang)
        session.draft_json = draft
        await _save_ivr_session(db, session)
        inv = build_prompt_payload(prompt_key="INVALID_INPUT", language=lang)
        inv["transcript"] = f"{inv['transcript']} {current_prompt['transcript']}"
        return session, inv

    if state == "AUTH_PIN":
        if not parsed.normalized.isdigit() or len(parsed.normalized) < 4:
            return await _invalid_retry(await _prompt_for_state(db, session))
        authed_user = await authenticate_pin_user(
            db,
            phone_number=session.caller_phone,
            pin=parsed.normalized,
            settings=settings,
            ip_address=ip_address,
        )
        session.user_id = authed_user.id
        session.session_state = "MAIN_MENU"
        session.retry_count = 0
        return session, await _prompt_for_state(db, session)

    user_doc = await db[collections.USERS].find_one({"_id": str(session.user_id)})
    user = User.from_mongo(user_doc)
    if user is None:
        raise AppError(
            code="ivr_unauthenticated",
            message="IVR session is not authenticated",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if state == "MAIN_MENU":
        if parsed.is_repeat_or_back:
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.is_help:
            await _save_ivr_session(db, session)
            return session, build_prompt_payload(prompt_key="HELP", language=lang)
        if parsed.numeric_value == 1:
            session.session_state = "SELL_SELECT_CROP"
            session.retry_count = 0
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value == 2:
            if not settings.ivr_advanced_features_enabled:
                status_key = await _classify_farmer_account_status(
                    db, farmer_id=user.id, now=now
                )
                await _save_ivr_session(db, session)
                return session, build_prompt_payload(prompt_key=status_key, language=lang)
            listing_docs = await (
                db[collections.PRODUCE_LISTINGS]
                .find({"farmer_id": str(user.id)})
                .sort("created_at", DESCENDING)
                .to_list(length=9)
            )
            listings = [
                x for d in listing_docs if (x := ProduceListing.from_mongo(d)) is not None
            ]
            if not listings:
                await _save_ivr_session(db, session)
                return session, build_prompt_payload(
                    prompt_key="NO_ACTIVE_LISTING", language=lang
                )
            if len(listings) == 1:
                await _save_ivr_session(db, session)
                return session, await _build_auction_status_prompt(
                    db, listing=listings[0], now=now, lang=lang
                )
            crops_by_id = await _crops_by_id(db, [str(item.crop_id) for item in listings])
            opts = []
            items_meta: list[dict[str, Any]] = []
            for idx, item in enumerate(listings, start=1):
                c = crops_by_id.get(str(item.crop_id))
                cname = (c.name_te if lang.startswith("te") else c.name_en) if c else "Crop"
                avail_kg = _grams_to_kg_value(item.available_quantity_grams)
                opts.append(f"{idx} {cname} {avail_kg}kg")
                items_meta.append(
                    {
                        "index": idx,
                        "crop_code": c.code if c else "",
                        "available_kg": avail_kg,
                        "auction_status": item.status.value,
                    }
                )
            draft["status_listing_ids"] = [str(item.id) for item in listings]
            draft["select_options_text"] = ", ".join(opts)
            draft["select_options_items"] = items_meta
            session.draft_json = draft
            session.session_state = "STATUS_SELECT_LISTING"
            session.retry_count = 0
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value == 3:
            if not settings.ivr_advanced_features_enabled:
                return await _invalid_retry(await _prompt_for_state(db, session))
            farmer_listing_docs = await db[collections.PRODUCE_LISTINGS].find(
                {"farmer_id": str(user.id)}
            ).to_list(length=100)
            farmer_listings = {
                str(x.id): x
                for d in farmer_listing_docs
                if (x := ProduceListing.from_mongo(d)) is not None
                and _ensure_utc(x.spoilage_deadline_at) > now
            }
            auction_docs = (
                await db[collections.AUCTIONS]
                .find({"listing_id": {"$in": list(farmer_listings.keys())}})
                .to_list(length=100)
                if farmer_listings
                else []
            )
            auction_map = {
                str(a.id): a for d in auction_docs if (a := Auction.from_mongo(d)) is not None
            }
            run_docs = (
                await db[collections.ALLOCATION_RUNS]
                .find(
                    {
                        "auction_id": {"$in": list(auction_map.keys())},
                        "status": AllocationRunStatus.SOLVED.value,
                        "is_approved": False,
                    }
                )
                .sort("created_at", DESCENDING)
                .to_list(length=9)
                if auction_map
                else []
            )
            pending_runs = [
                r
                for d in run_docs
                if (r := AllocationRun.from_mongo(d)) is not None
                and r.gross_revenue_paise > 0
            ]
            if not pending_runs:
                await _save_ivr_session(db, session)
                return session, build_prompt_payload(
                    prompt_key="NO_PENDING_OFFER", language=lang
                )
            if len(pending_runs) == 1:
                pending_run = pending_runs[0]
                alloc_docs = await db[collections.ALLOCATIONS].find(
                    {"allocation_run_id": str(pending_run.id)}
                ).to_list(length=100)
                allocs = [
                    alloc
                    for d in alloc_docs
                    if (alloc := Allocation.from_mongo(d)) is not None
                ]
                total_qty_kg = sum(a.allocated_quantity_grams for a in allocs) // 1000
                auction = auction_map.get(str(pending_run.auction_id))
                listing = farmer_listings.get(str(auction.listing_id)) if auction else None
                crop_doc = (
                    await db[collections.CROP_CATALOG].find_one({"_id": str(listing.crop_id)})
                    if listing
                    else None
                )
                crop = CropCatalog.from_mongo(crop_doc)
                draft["pending_run_id"] = str(pending_run.id)
                draft["offer_crop_code"] = crop.code if crop else ""
                draft["offer_crop_name"] = (
                    (crop.name_te if lang.startswith("te") else crop.name_en) if crop else "Crop"
                )
                draft["offer_qty_kg"] = total_qty_kg
                draft["offer_gross_inr"] = _paise_to_inr_value(pending_run.gross_revenue_paise)
                draft["offer_transport_inr"] = _paise_to_inr_value(
                    pending_run.transportation_cost_paise
                )
                draft["offer_net_inr"] = _paise_to_inr_value(
                    pending_run.estimated_net_revenue_paise
                )
                draft["offer_deadline_ist"] = (
                    _format_ist_short(listing.spoilage_deadline_at) if listing else ""
                )
                draft["offer_remaining_minutes"] = (
                    _remaining_minutes(listing.spoilage_deadline_at, now) if listing else None
                )
                session.draft_json = draft
                session.session_state = "OFFER_APPROVAL"
                session.retry_count = 0
                await _save_ivr_session(db, session)
                return session, await _prompt_for_state(db, session)
            crops_by_id = await _crops_by_id(
                db, [str(x.crop_id) for x in farmer_listings.values()]
            )
            offer_items: list[dict[str, Any]] = []
            for idx, r in enumerate(pending_runs, start=1):
                a = auction_map.get(str(r.auction_id))
                lst = farmer_listings.get(str(a.listing_id)) if a else None
                c = crops_by_id.get(str(lst.crop_id)) if lst else None
                offer_items.append(
                    {
                        "index": idx,
                        "crop_code": c.code if c else "",
                        "qty_kg": _grams_to_kg_value(
                            lst.reserved_quantity_grams if lst else 0
                        ),
                        "net_inr": _paise_to_inr_value(r.estimated_net_revenue_paise),
                    }
                )
            draft["pending_run_ids"] = [str(r.id) for r in pending_runs]
            draft["select_options_text"] = ", ".join(
                f"{idx} Rs {r.estimated_net_revenue_paise // 100}"
                for idx, r in enumerate(pending_runs, start=1)
            )
            draft["select_options_items"] = offer_items
            session.draft_json = draft
            session.session_state = "OFFER_SELECT"
            session.retry_count = 0
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value == 4:
            if not settings.ivr_advanced_features_enabled:
                return await _invalid_retry(await _prompt_for_state(db, session))
            editable_docs = await (
                db[collections.PRODUCE_LISTINGS]
                .find(
                    {
                        "farmer_id": str(user.id),
                        "status": ListingStatus.ACTIVE.value,
                        "reserved_quantity_grams": 0,
                        "collected_quantity_grams": 0,
                    }
                )
                .sort("created_at", DESCENDING)
                .to_list(length=9)
            )
            editable = [
                x for d in editable_docs if (x := ProduceListing.from_mongo(d)) is not None
            ]
            if not editable:
                await _save_ivr_session(db, session)
                return session, build_prompt_payload(
                    prompt_key="NO_ACTIVE_LISTING", language=lang
                )
            crops_by_id = await _crops_by_id(db, [str(x.crop_id) for x in editable])
            if len(editable) == 1:
                c0 = crops_by_id.get(str(editable[0].crop_id))
                draft["edit_listing_id"] = str(editable[0].id)
                draft["edit_crop_code"] = c0.code if c0 else ""
                draft["existing_price_inr"] = _paise_to_inr_value(
                    editable[0].floor_price_paise_per_kg
                )
                session.draft_json = draft
                session.session_state = "PRICE_ENTER_NEW"
                session.retry_count = 0
                await _save_ivr_session(db, session)
                return session, await _prompt_for_state(db, session)
            draft["edit_listing_ids"] = [str(x.id) for x in editable]
            draft["select_options_text"] = ", ".join(
                f"{idx} {x.available_quantity_grams // 1000}kg "
                f"Rs {x.floor_price_paise_per_kg // 100}"
                for idx, x in enumerate(editable, start=1)
            )
            draft["select_options_items"] = [
                {
                    "index": idx,
                    "crop_code": (c.code if (c := crops_by_id.get(str(x.crop_id))) else ""),
                    "available_kg": _grams_to_kg_value(x.available_quantity_grams),
                    "floor_price_inr": _paise_to_inr_value(x.floor_price_paise_per_kg),
                }
                for idx, x in enumerate(editable, start=1)
            ]
            session.draft_json = draft
            session.session_state = "PRICE_SELECT_LISTING"
            session.retry_count = 0
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value == 5:
            if not settings.ivr_advanced_features_enabled:
                return await _invalid_retry(await _prompt_for_state(db, session))
            cancellable_docs = await (
                db[collections.PRODUCE_LISTINGS]
                .find(
                    {
                        "farmer_id": str(user.id),
                        "status": {
                            "$in": [
                                ListingStatus.ACTIVE.value,
                                ListingStatus.PARTIALLY_ALLOCATED.value,
                            ]
                        },
                        "available_quantity_grams": {"$gt": 0},
                    }
                )
                .sort("created_at", DESCENDING)
                .to_list(length=9)
            )
            cancellable = [
                x for d in cancellable_docs if (x := ProduceListing.from_mongo(d)) is not None
            ]
            if not cancellable:
                await _save_ivr_session(db, session)
                return session, build_prompt_payload(
                    prompt_key="NO_ACTIVE_LISTING", language=lang
                )
            crops_by_id = await _crops_by_id(db, [str(x.crop_id) for x in cancellable])
            if len(cancellable) == 1:
                c0 = crops_by_id.get(str(cancellable[0].crop_id))
                draft["cancel_listing_id"] = str(cancellable[0].id)
                draft["cancel_crop_code"] = c0.code if c0 else ""
                draft["cancel_uncommitted_kg"] = _grams_to_kg_value(
                    cancellable[0].available_quantity_grams
                )
                session.draft_json = draft
                session.session_state = "CANCEL_CONFIRM"
                session.retry_count = 0
                await _save_ivr_session(db, session)
                return session, await _prompt_for_state(db, session)
            draft["cancel_listing_ids"] = [str(x.id) for x in cancellable]
            draft["select_options_text"] = ", ".join(
                f"{idx} {x.available_quantity_grams // 1000}kg"
                for idx, x in enumerate(cancellable, start=1)
            )
            draft["select_options_items"] = [
                {
                    "index": idx,
                    "crop_code": (c.code if (c := crops_by_id.get(str(x.crop_id))) else ""),
                    "available_kg": _grams_to_kg_value(x.available_quantity_grams),
                }
                for idx, x in enumerate(cancellable, start=1)
            ]
            session.draft_json = draft
            session.session_state = "CANCEL_SELECT_LISTING"
            session.retry_count = 0
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        return await _invalid_retry(await _prompt_for_state(db, session))

    if state == "STATUS_SELECT_LISTING":
        ids = list(draft.get("status_listing_ids") or [])
        if parsed.is_repeat_or_back:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or not (1 <= parsed.numeric_value <= len(ids)):
            return await _invalid_retry(await _prompt_for_state(db, session))
        chosen_id = ids[parsed.numeric_value - 1]
        chosen_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": chosen_id, "farmer_id": str(user.id)}
        )
        chosen = ProduceListing.from_mongo(chosen_doc)
        if chosen is None:
            return await _invalid_retry(await _prompt_for_state(db, session))
        session.session_state = "MAIN_MENU"
        await _save_ivr_session(db, session)
        return session, await _build_auction_status_prompt(
            db, listing=chosen, now=now, lang=lang
        )

    if state == "OFFER_SELECT":
        ids = list(draft.get("pending_run_ids") or [])
        if parsed.is_repeat_or_back:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or not (1 <= parsed.numeric_value <= len(ids)):
            return await _invalid_retry(await _prompt_for_state(db, session))
        run_id_str = ids[parsed.numeric_value - 1]
        run_doc = await db[collections.ALLOCATION_RUNS].find_one({"_id": run_id_str})
        chosen_run = AllocationRun.from_mongo(run_doc)
        if chosen_run is None or chosen_run.is_approved:
            return await _invalid_retry(await _prompt_for_state(db, session))
        alloc_docs = await db[collections.ALLOCATIONS].find(
            {"allocation_run_id": str(chosen_run.id)}
        ).to_list(length=100)
        allocs = [alloc for d in alloc_docs if (alloc := Allocation.from_mongo(d)) is not None]
        auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(chosen_run.auction_id)})
        auction = Auction.from_mongo(auction_doc)
        listing_doc = (
            await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(auction.listing_id)})
            if auction
            else None
        )
        listing = ProduceListing.from_mongo(listing_doc)
        crop_doc = (
            await db[collections.CROP_CATALOG].find_one({"_id": str(listing.crop_id)})
            if listing
            else None
        )
        crop = CropCatalog.from_mongo(crop_doc)
        draft["pending_run_id"] = str(chosen_run.id)
        draft["offer_crop_code"] = crop.code if crop else ""
        draft["offer_crop_name"] = (
            (crop.name_te if lang.startswith("te") else crop.name_en) if crop else "Crop"
        )
        draft["offer_qty_kg"] = sum(a.allocated_quantity_grams for a in allocs) // 1000
        draft["offer_gross_inr"] = _paise_to_inr_value(chosen_run.gross_revenue_paise)
        draft["offer_transport_inr"] = _paise_to_inr_value(chosen_run.transportation_cost_paise)
        draft["offer_net_inr"] = _paise_to_inr_value(chosen_run.estimated_net_revenue_paise)
        draft["offer_deadline_ist"] = (
            _format_ist_short(listing.spoilage_deadline_at) if listing else ""
        )
        draft["offer_remaining_minutes"] = (
            _remaining_minutes(listing.spoilage_deadline_at, now) if listing else None
        )
        session.draft_json = draft
        session.session_state = "OFFER_APPROVAL"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "PRICE_SELECT_LISTING":
        ids = list(draft.get("edit_listing_ids") or [])
        if parsed.is_repeat_or_back:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or not (1 <= parsed.numeric_value <= len(ids)):
            return await _invalid_retry(await _prompt_for_state(db, session))
        edit_id = ids[parsed.numeric_value - 1]
        edit_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": edit_id, "farmer_id": str(user.id)}
        )
        edit_listing = ProduceListing.from_mongo(edit_doc)
        if edit_listing is None:
            return await _invalid_retry(await _prompt_for_state(db, session))
        edit_crop_doc = await db[collections.CROP_CATALOG].find_one(
            {"_id": str(edit_listing.crop_id)}
        )
        edit_crop = CropCatalog.from_mongo(edit_crop_doc)
        draft["edit_listing_id"] = edit_id
        draft["edit_crop_code"] = edit_crop.code if edit_crop else ""
        draft["existing_price_inr"] = _paise_to_inr_value(edit_listing.floor_price_paise_per_kg)
        session.draft_json = draft
        session.session_state = "PRICE_ENTER_NEW"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "PRICE_ENTER_NEW":
        if parsed.is_repeat_or_back:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or parsed.numeric_value <= 0:
            return await _invalid_retry(await _prompt_for_state(db, session))
        draft["new_price_inr"] = parsed.numeric_value
        session.draft_json = draft
        session.session_state = "PRICE_CONFIRM"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "PRICE_CONFIRM":
        if parsed.is_repeat_or_back or parsed.numeric_value == 2:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value != 1:
            return await _invalid_retry(await _prompt_for_state(db, session))
        edit_id = draft.get("edit_listing_id")
        new_price = int(draft.get("new_price_inr", 0))
        if not edit_id or new_price <= 0:
            return await _invalid_retry(await _prompt_for_state(db, session))
        await update_produce_listing(
            db,
            listing_id=uuid.UUID(str(edit_id)),
            payload=UpdateListingRequest(floor_price_paise_per_kg=new_price * 100),
            current_user=user,
            ip_address=ip_address,
        )
        session.session_state = "MAIN_MENU"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, build_prompt_payload(prompt_key="PRICE_UPDATED", language=lang)

    if state == "CANCEL_SELECT_LISTING":
        ids = list(draft.get("cancel_listing_ids") or [])
        if parsed.is_repeat_or_back:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or not (1 <= parsed.numeric_value <= len(ids)):
            return await _invalid_retry(await _prompt_for_state(db, session))
        cancel_id = ids[parsed.numeric_value - 1]
        cancel_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": cancel_id, "farmer_id": str(user.id)}
        )
        cancel_listing = ProduceListing.from_mongo(cancel_doc)
        if cancel_listing is None:
            return await _invalid_retry(await _prompt_for_state(db, session))
        cancel_crop_doc = await db[collections.CROP_CATALOG].find_one(
            {"_id": str(cancel_listing.crop_id)}
        )
        cancel_crop = CropCatalog.from_mongo(cancel_crop_doc)
        draft["cancel_listing_id"] = cancel_id
        draft["cancel_crop_code"] = cancel_crop.code if cancel_crop else ""
        draft["cancel_uncommitted_kg"] = _grams_to_kg_value(
            cancel_listing.available_quantity_grams
        )
        session.draft_json = draft
        session.session_state = "CANCEL_CONFIRM"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "CANCEL_CONFIRM":
        if parsed.is_repeat_or_back or parsed.numeric_value == 2:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value != 1:
            return await _invalid_retry(await _prompt_for_state(db, session))
        cancel_id = draft.get("cancel_listing_id")
        if not cancel_id:
            return await _invalid_retry(await _prompt_for_state(db, session))
        await cancel_uncommitted_inventory(
            db,
            listing_id=uuid.UUID(str(cancel_id)),
            current_user=user,
            ip_address=ip_address,
        )
        session.session_state = "MAIN_MENU"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, build_prompt_payload(prompt_key="LISTING_CANCELLED", language=lang)

    if state == "SELL_SELECT_CROP":
        if parsed.is_repeat_or_back:
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        crops = await _ordered_ivr_crops(db)
        chosen = None
        if parsed.numeric_value is not None:
            mapped_code = IVR_CROP_KEYPAD_CODES.get(parsed.numeric_value)
            if mapped_code:
                chosen = next((c for c in crops if c.code.upper() == mapped_code), None)
            elif 1 <= parsed.numeric_value <= len(crops):
                chosen = crops[parsed.numeric_value - 1]
        if chosen is None:
            return await _invalid_retry(await _prompt_for_state(db, session))
        draft["crop_id"] = str(chosen.id)
        draft["crop_code"] = chosen.code
        draft["crop_name"] = chosen.name_te if lang.startswith("te") else chosen.name_en
        session.draft_json = draft
        session.session_state = "SELL_ENTER_QUANTITY"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "SELL_ENTER_QUANTITY":
        if parsed.is_repeat_or_back:
            session.session_state = "SELL_SELECT_CROP"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or parsed.numeric_value <= 0:
            return await _invalid_retry(await _prompt_for_state(db, session))
        draft["quantity_kg"] = parsed.numeric_value
        session.draft_json = draft
        session.session_state = "SELL_ENTER_PRICE"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "SELL_ENTER_PRICE":
        if parsed.is_repeat_or_back:
            session.session_state = "SELL_ENTER_QUANTITY"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value is None or parsed.numeric_value <= 0:
            return await _invalid_retry(await _prompt_for_state(db, session))
        draft["price_inr"] = parsed.numeric_value
        session.draft_json = draft
        session.session_state = "SELL_SELECT_URGENCY"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "SELL_SELECT_URGENCY":
        if parsed.is_repeat_or_back:
            session.session_state = "SELL_ENTER_PRICE"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value not in URGENCY_KEYPAD_MAP:
            return await _invalid_retry(await _prompt_for_state(db, session))
        urgency = URGENCY_KEYPAD_MAP[parsed.numeric_value]
        schedule = compute_deadline_schedule(now=now, urgency_option=urgency)
        draft["urgency_option"] = urgency
        draft["deadline_ist"] = _format_ist_short(schedule.collection_deadline_at)
        draft["remaining_minutes"] = _remaining_minutes(schedule.collection_deadline_at, now)
        session.draft_json = draft
        session.session_state = "SELL_CONFIRM"
        session.retry_count = 0
        await _save_ivr_session(db, session)
        return session, await _prompt_for_state(db, session)

    if state == "SELL_CONFIRM":
        if parsed.is_repeat_or_back or parsed.numeric_value == 2:
            session.session_state = "SELL_ENTER_QUANTITY"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.is_help:
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.numeric_value != 1:
            return await _invalid_retry(await _prompt_for_state(db, session))

        if draft.get("created_listing_id"):
            short_id = str(draft["created_listing_id"])[:8]
            return session, build_prompt_payload(
                prompt_key="SELL_CREATED", language=lang, params={"short_id": short_id}
            )

        profile_doc = await db[collections.FARMER_PROFILES].find_one(
            {"user_id": str(user.id)}
        )
        profile = FarmerProfile.from_mongo(profile_doc)
        approx_loc = f"{profile.village}, {profile.district}" if profile else "Local Village"
        pickup_addr = profile.exact_pickup_address if profile else "Village Collection Point"

        listing_res = await create_produce_listing(
            db,
            payload=CreateListingRequest(
                farmer_id=user.id,
                crop_id=uuid.UUID(str(draft["crop_id"])),
                quantity_value=float(draft["quantity_kg"]),
                quantity_unit="KG",
                floor_price_paise_per_kg=int(draft["price_inr"]) * 100,
                harvested_at=now - timedelta(hours=1),
                urgency_option=draft["urgency_option"],
                approx_location_label=approx_loc,
                exact_pickup_address=pickup_addr,
                consent_confirmed=True,
            ),
            current_user=user,
            ip_address=ip_address,
        )
        draft["created_listing_id"] = str(listing_res.id)
        session.draft_json = draft
        session.session_state = "MAIN_MENU"
        await _save_ivr_session(db, session)
        return session, build_prompt_payload(
            prompt_key="SELL_CREATED",
            language=lang,
            params={"short_id": str(listing_res.id)[:8]},
        )

    if state == "OFFER_APPROVAL":
        if parsed.is_repeat_or_back:
            await _save_ivr_session(db, session)
            return session, await _prompt_for_state(db, session)
        if parsed.is_help:
            await _save_ivr_session(db, session)
            return session, build_prompt_payload(prompt_key="HELP", language=lang)
        run_id_str = draft.get("pending_run_id")
        if parsed.numeric_value == 1 and run_id_str:
            await approve_allocation_run(
                db,
                run_id=uuid.UUID(str(run_id_str)),
                current_user=user,
                ip_address=ip_address,
            )
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, build_prompt_payload(prompt_key="OFFER_APPROVED", language=lang)
        if parsed.numeric_value == 2:
            await record_audit_event(
                db,
                actor_user_id=user.id,
                action="IVR_OFFER_REJECTED",
                resource_type="allocation_run",
                resource_id=str(run_id_str) if run_id_str else None,
                ip_address=ip_address,
            )
            session.session_state = "MAIN_MENU"
            await _save_ivr_session(db, session)
            return session, build_prompt_payload(prompt_key="OFFER_REJECTED", language=lang)
        return await _invalid_retry(await _prompt_for_state(db, session))

    session.session_state = "MAIN_MENU"
    await _save_ivr_session(db, session)
    return session, await _prompt_for_state(db, session)


async def process_dtmf_step(
    db: AsyncDatabase[dict[str, Any]],
    *,
    session_id: uuid.UUID,
    raw_digits: str,
    settings: Settings,
    webhook_id: str | None = None,
    ip_address: str | None = None,
    session: IvrSession | None = None,
) -> tuple[IvrSession, dict[str, Any]]:
    """Advance the IVR state machine and persist the resolved prompt in one DB write."""
    session, prompt = await _process_dtmf_step_inner(
        db,
        session_id=session_id,
        raw_digits=raw_digits,
        settings=settings,
        webhook_id=webhook_id,
        ip_address=ip_address,
        session=session,
    )
    draft = dict(session.draft_json)
    draft["last_prompt"] = prompt
    session.draft_json = draft
    await _save_ivr_session(db, session, upsert=True)
    return session, prompt
