"""Versioned MongoDB schema validation and index initialization scripts."""

import asyncio
import logging
from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import CollectionInvalid

from app.db import collections
from app.db.mongo import close_mongo_clients, get_database
from app.shared.time import utc_now

logger = logging.getLogger(__name__)

COLLECTION_VALIDATORS: dict[str, dict[str, Any]] = {
    collections.USERS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "full_name",
                "preferred_language",
                "role",
                "is_active",
                "failed_pin_attempts",
                "created_at",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "email": {"bsonType": ["string", "null"]},
                "phone_number": {"bsonType": ["string", "null"]},
                "full_name": {"bsonType": "string", "minLength": 1},
                "preferred_language": {"bsonType": "string"},
                "role": {"enum": ["FARMER", "BUYER", "OPERATOR", "ADMIN"]},
                "failed_pin_attempts": {"bsonType": ["int", "long"], "minimum": 0},
                "is_phone_verified": {"bsonType": "bool"},
                "is_active": {"bsonType": "bool"},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    collections.BUYER_PROFILES: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["_id", "user_id", "business_name", "district", "reliability_score"],
            "properties": {
                "_id": {"bsonType": "string"},
                "user_id": {"bsonType": "string"},
                "reliability_score": {"bsonType": ["int", "long"], "minimum": 0, "maximum": 100},
            },
        }
    },
    collections.PRODUCE_LISTINGS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "farmer_id",
                "crop_id",
                "status",
                "total_quantity_grams",
                "available_quantity_grams",
                "reserved_quantity_grams",
                "collected_quantity_grams",
                "floor_price_paise_per_kg",
                "harvested_at",
                "spoilage_deadline_at",
                "version",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "farmer_id": {"bsonType": "string"},
                "crop_id": {"bsonType": "string"},
                "total_quantity_grams": {"bsonType": ["int", "long"], "minimum": 1},
                "available_quantity_grams": {"bsonType": ["int", "long"], "minimum": 0},
                "reserved_quantity_grams": {"bsonType": ["int", "long"], "minimum": 0},
                "collected_quantity_grams": {"bsonType": ["int", "long"], "minimum": 0},
                "floor_price_paise_per_kg": {"bsonType": ["int", "long"], "minimum": 1},
                "version": {"bsonType": ["int", "long"], "minimum": 1},
                "harvested_at": {"bsonType": "date"},
                "spoilage_deadline_at": {"bsonType": "date"},
            },
        }
    },
    collections.AUCTIONS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "listing_id",
                "status",
                "min_bid_paise_per_kg",
                "min_increment_paise_per_kg",
                "starts_at",
                "ends_at",
                "hard_close_at",
                "soft_close_extended_seconds",
                "soft_close_max_extension_seconds",
                "version",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "listing_id": {"bsonType": "string"},
                "status": {"enum": ["SCHEDULED", "OPEN", "CLOSING", "CLOSED", "CANCELLED"]},
                "min_bid_paise_per_kg": {"bsonType": ["int", "long"], "minimum": 1},
                "min_increment_paise_per_kg": {"bsonType": ["int", "long"], "minimum": 1},
                "soft_close_extended_seconds": {"bsonType": ["int", "long"], "minimum": 0},
                "version": {"bsonType": ["int", "long"], "minimum": 1},
            },
        }
    },
    collections.BID_REVISIONS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "auction_id",
                "buyer_id",
                "revision_number",
                "bid_price_paise_per_kg",
                "requested_quantity_grams",
                "min_acceptable_grams",
                "estimated_transport_cost_paise",
                "idempotency_key",
                "is_active",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "auction_id": {"bsonType": "string"},
                "buyer_id": {"bsonType": "string"},
                "revision_number": {"bsonType": ["int", "long"], "minimum": 1},
                "bid_price_paise_per_kg": {"bsonType": ["int", "long"], "minimum": 1},
                "requested_quantity_grams": {"bsonType": ["int", "long"], "minimum": 1},
                "min_acceptable_grams": {"bsonType": ["int", "long"], "minimum": 1},
                "estimated_transport_cost_paise": {"bsonType": ["int", "long"], "minimum": 0},
                "is_active": {"bsonType": "bool"},
            },
        }
    },
    collections.ALLOCATIONS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "allocation_run_id",
                "auction_id",
                "buyer_id",
                "allocated_quantity_grams",
                "unit_price_paise_per_kg",
                "transport_cost_paise",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "allocated_quantity_grams": {"bsonType": ["int", "long"], "minimum": 1},
                "unit_price_paise_per_kg": {"bsonType": ["int", "long"], "minimum": 1},
                "transport_cost_paise": {"bsonType": ["int", "long"], "minimum": 0},
            },
        }
    },
    collections.ORDERS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "allocation_id",
                "listing_id",
                "farmer_id",
                "buyer_id",
                "status",
                "quantity_grams",
                "total_amount_paise",
                "transport_cost_paise",
                "version",
            ],
            "properties": {
                "_id": {"bsonType": "string"},
                "quantity_grams": {"bsonType": ["int", "long"], "minimum": 1},
                "total_amount_paise": {"bsonType": ["int", "long"], "minimum": 0},
                "transport_cost_paise": {"bsonType": ["int", "long"], "minimum": 0},
                "version": {"bsonType": ["int", "long"], "minimum": 1},
            },
        }
    },
    collections.COLLECTION_RECORDS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["_id", "order_id", "collected_quantity_grams"],
            "properties": {
                "_id": {"bsonType": "string"},
                "order_id": {"bsonType": "string"},
                "collected_quantity_grams": {"bsonType": ["int", "long"], "minimum": 1},
            },
        }
    },
    collections.SCHEDULED_JOBS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["_id", "job_type", "payload_json", "run_at", "status", "attempts"],
            "properties": {
                "_id": {"bsonType": "string"},
                "job_type": {"bsonType": "string"},
                "status": {"enum": ["PENDING", "RUNNING", "COMPLETED", "FAILED", "DEAD_LETTER"]},
                "attempts": {"bsonType": ["int", "long"], "minimum": 0},
            },
        }
    },
}

COLLECTION_INDEXES: dict[str, list[IndexModel]] = {
    collections.USERS: [
        IndexModel(
            [("email", ASCENDING)],
            name="uq_users_email",
            unique=True,
            partialFilterExpression={"email": {"$type": "string"}},
        ),
        IndexModel(
            [("phone_number", ASCENDING)],
            name="uq_users_phone_number",
            unique=True,
            partialFilterExpression={"phone_number": {"$type": "string"}},
        ),
        IndexModel([("role", ASCENDING)], name="ix_users_role"),
    ],
    collections.REFRESH_TOKENS: [
        IndexModel([("token_hash", ASCENDING)], name="uq_refresh_token_hash", unique=True),
        IndexModel([("user_id", ASCENDING)], name="ix_refresh_tokens_user_id"),
        IndexModel([("family_id", ASCENDING)], name="ix_refresh_tokens_family_id"),
    ],
    collections.FARMER_PROFILES: [
        IndexModel([("user_id", ASCENDING)], name="uq_farmer_profile_user_id", unique=True),
    ],
    collections.BUYER_PROFILES: [
        IndexModel([("user_id", ASCENDING)], name="uq_buyer_profile_user_id", unique=True),
    ],
    collections.ASSISTED_ACCESS_RELATIONSHIPS: [
        IndexModel(
            [("operator_id", ASCENDING), ("farmer_id", ASCENDING)],
            name="uq_operator_farmer",
            unique=True,
        ),
        IndexModel(
            [("operator_id", ASCENDING), ("is_active", ASCENDING)],
            name="ix_assisted_access_operator_active",
        ),
    ],
    collections.PHONE_OTP_CHALLENGES: [
        IndexModel(
            [("phone_number", ASCENDING), ("purpose", ASCENDING), ("created_at", DESCENDING)],
            name="ix_phone_otp_phone_purpose",
        ),
    ],
    collections.CROP_CATALOG: [
        IndexModel([("code", ASCENDING)], name="uq_crop_catalog_code", unique=True),
    ],
    collections.PRODUCE_LISTINGS: [
        IndexModel(
            [("farmer_id", ASCENDING), ("status", ASCENDING)],
            name="ix_produce_listings_farmer_status",
        ),
        IndexModel(
            [("status", ASCENDING), ("spoilage_deadline_at", ASCENDING)],
            name="ix_produce_listings_status_deadline",
        ),
    ],
    collections.AUCTIONS: [
        IndexModel([("listing_id", ASCENDING)], name="uq_auctions_listing_id", unique=True),
        IndexModel(
            [("status", ASCENDING), ("ends_at", ASCENDING)],
            name="ix_auctions_status_ends_at",
        ),
    ],
    collections.BID_REVISIONS: [
        IndexModel(
            [("auction_id", ASCENDING), ("buyer_id", ASCENDING), ("revision_number", ASCENDING)],
            name="uq_bid_revision",
            unique=True,
        ),
        IndexModel(
            [("auction_id", ASCENDING), ("buyer_id", ASCENDING), ("idempotency_key", ASCENDING)],
            name="uq_bid_idempotency",
            unique=True,
        ),
        IndexModel(
            [("auction_id", ASCENDING), ("is_active", ASCENDING)],
            name="ix_bid_revisions_auction_active",
        ),
    ],
    collections.ALLOCATION_RUNS: [
        IndexModel([("auction_id", ASCENDING)], name="ix_allocation_runs_auction_id"),
    ],
    collections.ALLOCATIONS: [
        IndexModel([("allocation_run_id", ASCENDING)], name="ix_allocations_run_id"),
        IndexModel([("auction_id", ASCENDING)], name="ix_allocations_auction_id"),
    ],
    collections.ORDERS: [
        IndexModel([("allocation_id", ASCENDING)], name="uq_orders_allocation_id", unique=True),
        IndexModel([("buyer_id", ASCENDING), ("status", ASCENDING)], name="ix_orders_buyer_status"),
        IndexModel(
            [("farmer_id", ASCENDING), ("status", ASCENDING)],
            name="ix_orders_farmer_status",
        ),
        IndexModel([("listing_id", ASCENDING)], name="ix_orders_listing_id"),
    ],
    collections.COLLECTION_RECORDS: [
        IndexModel([("order_id", ASCENDING)], name="uq_collection_records_order_id", unique=True),
    ],
    collections.DISPUTE_CASES: [
        IndexModel([("status", ASCENDING)], name="ix_dispute_cases_status"),
        IndexModel([("order_id", ASCENDING)], name="ix_dispute_cases_order_id"),
    ],
    collections.BUYER_RELIABILITY_EVENTS: [
        IndexModel([("buyer_id", ASCENDING)], name="ix_buyer_reliability_buyer_id"),
    ],
    collections.IVR_SESSIONS: [
        IndexModel([("caller_phone", ASCENDING)], name="ix_ivr_sessions_caller_phone"),
        IndexModel([("external_call_id", ASCENDING)], name="ix_ivr_sessions_external_call_id"),
        IndexModel(
            [("external_call_id", ASCENDING), ("ended_at", ASCENDING)],
            name="ix_ivr_sessions_call_sid_ended_at",
        ),
    ],
    collections.TRANSPORT_QUOTES: [
        IndexModel(
            [("listing_id", ASCENDING), ("buyer_id", ASCENDING)],
            name="ix_transport_quotes_listing_buyer",
        ),
    ],
    collections.ROAD_DISTANCE_CACHE: [
        IndexModel(
            [("origin_key", ASCENDING), ("dest_key", ASCENDING)],
            name="uq_road_distance_cache_pair",
            unique=True,
        ),
    ],
    collections.MARKET_REFERENCE_PRICES: [
        IndexModel(
            [("commodity_code", ASCENDING), ("observed_at", DESCENDING)],
            name="ix_market_prices_commodity_obs",
        ),
    ],
    collections.NOTIFICATIONS: [
        IndexModel(
            [("user_id", ASCENDING), ("is_read", ASCENDING)],
            name="ix_notifications_user_unread",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("event_id", ASCENDING), ("channel", ASCENDING)],
            name="uq_notification_user_event_channel",
            unique=True,
        ),
    ],
    collections.SCHEDULED_JOBS: [
        IndexModel(
            [("status", ASCENDING), ("run_at", ASCENDING), ("lease_expires_at", ASCENDING)],
            name="ix_scheduled_jobs_status_run_at_lease",
        ),
        IndexModel(
            [("idempotency_key", ASCENDING)],
            name="uq_scheduled_jobs_idempotency_key",
            unique=True,
            partialFilterExpression={"idempotency_key": {"$type": "string"}},
        ),
    ],
    collections.TRANSACTIONAL_OUTBOX_EVENTS: [
        IndexModel(
            [("published_at", ASCENDING), ("created_at", ASCENDING)],
            name="ix_outbox_unpublished",
        ),
    ],
    collections.AUDIT_EVENTS: [
        IndexModel(
            [("actor_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_audit_events_actor_created",
        ),
        IndexModel(
            [("resource_type", ASCENDING), ("resource_id", ASCENDING)],
            name="ix_audit_events_resource",
        ),
    ],
    collections.IDEMPOTENCY_RECORDS: [
        IndexModel(
            [("idempotency_key", ASCENDING), ("actor_user_id", ASCENDING), ("endpoint", ASCENDING)],
            name="uq_idempotency_key_actor_endpoint",
            unique=True,
        ),
    ],
}

ALL_COLLECTIONS: tuple[str, ...] = (
    collections.USERS,
    collections.FARMER_PROFILES,
    collections.BUYER_PROFILES,
    collections.ASSISTED_ACCESS_RELATIONSHIPS,
    collections.PHONE_OTP_CHALLENGES,
    collections.REFRESH_TOKENS,
    collections.CROP_CATALOG,
    collections.PRODUCE_LISTINGS,
    collections.AUCTIONS,
    collections.BID_REVISIONS,
    collections.ALLOCATION_RUNS,
    collections.ALLOCATIONS,
    collections.ORDERS,
    collections.COLLECTION_RECORDS,
    collections.DISPUTE_CASES,
    collections.BUYER_RELIABILITY_EVENTS,
    collections.IVR_SESSIONS,
    collections.ROAD_DISTANCE_CACHE,
    collections.TRANSPORT_QUOTES,
    collections.MARKET_REFERENCE_PRICES,
    collections.NOTIFICATIONS,
    collections.SCHEDULED_JOBS,
    collections.TRANSACTIONAL_OUTBOX_EVENTS,
    collections.AUDIT_EVENTS,
    collections.IDEMPOTENCY_RECORDS,
    collections.SCHEMA_MIGRATIONS,
)


async def ensure_default_crop_catalog(db: AsyncDatabase[dict[str, Any]]) -> None:
    """Idempotently ensure default multilingual crops exist in crop_catalog."""
    from app.modules.listings.models import CropCatalog

    defaults = [
        ("TOMATO", "Tomato", "టమాటా", "टमाटर", "தக்காளி", 48),
        ("ONION", "Onion", "ఉల్లిపాయ", "प्याज", "வெங்காயம்", 168),
        ("BRINJAL", "Brinjal", "వంకాయ", "बैंगन", "கத்தரிக்காய்", 72),
    ]
    for code, name_en, name_te, name_hi, name_ta, shelf_hours in defaults:
        existing = await db[collections.CROP_CATALOG].find_one({"code": code})
        if existing is None:
            crop = CropCatalog(
                code=code,
                name_en=name_en,
                name_te=name_te,
                name_hi=name_hi,
                name_ta=name_ta,
                default_shelf_life_hours=shelf_hours,
                is_active=True,
            )
            await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        elif not existing.get("name_hi") or not existing.get("name_ta"):
            await db[collections.CROP_CATALOG].update_one(
                {"_id": existing["_id"]},
                {"$set": {"name_hi": name_hi, "name_ta": name_ta}},
            )


async def ensure_default_admin(db: AsyncDatabase[dict[str, Any]]) -> None:
    """Idempotently ensure the primary platform administrator account exists."""
    from app.core.security import hash_secret
    from app.modules.users.models import User, UserRole

    phone = "+919000000099"
    existing = await db[collections.USERS].find_one({"phone_number": phone})
    if existing is None:
        admin_user = User(
            email="admin@polamraksha.local",
            phone_number=phone,
            full_name="PolamRaksha Admin",
            preferred_language="en",
            role=UserRole.ADMIN,
            pin_hash=hash_secret("9999"),
            is_phone_verified=True,
            is_active=True,
        )
        await db[collections.USERS].insert_one(admin_user.to_mongo())
        return

    updates: dict[str, Any] = {}
    if existing.get("full_name") == "PolamRaksha Demo Admin":
        updates["full_name"] = "PolamRaksha Admin"
    if existing.get("email") == "demo.admin@polamraksha.local":
        updates["email"] = "admin@polamraksha.local"
    if updates:
        await db[collections.USERS].update_one({"_id": existing["_id"]}, {"$set": updates})


async def apply_migrations(db: AsyncDatabase[dict[str, Any]]) -> list[str]:
    """Idempotently create collections, apply JSON Schema validators, and build indexes."""
    existing = set(await db.list_collection_names())
    applied: list[str] = []

    for name in ALL_COLLECTIONS:
        validator = COLLECTION_VALIDATORS.get(name)
        if name not in existing:
            try:
                if validator is not None:
                    await db.create_collection(
                        name,
                        validator=validator,
                        validationLevel="strict",
                        validationAction="error",
                    )
                else:
                    await db.create_collection(name)
            except CollectionInvalid:
                pass
        elif validator is not None:
            await db.command(
                {
                    "collMod": name,
                    "validator": validator,
                    "validationLevel": "strict",
                    "validationAction": "error",
                }
            )

    for name, index_models in COLLECTION_INDEXES.items():
        if index_models:
            await db[name].create_indexes(index_models)

    migration_id = "0001_initial_mongodb_collections_and_indexes"
    already = await db[collections.SCHEMA_MIGRATIONS].find_one({"_id": migration_id})
    if already is None:
        await db[collections.SCHEMA_MIGRATIONS].insert_one(
            {
                "_id": migration_id,
                "description": (
                    "Initialize PolamRaksha MongoDB collections, "
                    "JSON Schema validators, and indexes"
                ),
                "applied_at": utc_now(),
            }
        )
        applied.append(migration_id)

    return applied


async def _main() -> None:
    db = get_database()
    try:
        applied = await apply_migrations(db)
        logger.info("MongoDB migrations complete (newly applied: %s)", applied or "none")
    finally:
        await close_mongo_clients()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_main())
