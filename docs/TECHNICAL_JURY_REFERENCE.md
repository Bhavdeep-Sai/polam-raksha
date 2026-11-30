# PolamRaksha — Technical Jury Reference (SolveX 2026)

1. **What real-world problem does PolamRaksha solve?**  
   Small and marginal farmers face distress sales and spoilage when perishable crops (e.g., tomatoes, onions, brinjal) cannot be sold at local mandis before quality degrades, especially when farmers only own keypad phones or have no personal phone.

2. **How is it different from a conventional agricultural marketplace?**  
   Instead of static classifieds or single-buyer negotiation, PolamRaksha runs deadline-aware competitive auctions paired with constrained multi-buyer optimization (OR-Tools CP-SAT), supports keypad-phone Telugu IVR and authorized operator assistance on the exact same backend services, and includes automatic standby-buyer recovery when a buyer cancels.

3. **Why Google OR-Tools CP-SAT?**  
   Allocating a perishable lot across multiple buyers with minimum acceptable quantities (`min_acceptable_grams`), partial fills, collection deadlines before spoilage, and reserve prices is an integer-constrained combinatorial problem. CP-SAT solves it deterministically in milliseconds with exact integer arithmetic.

4. **What decision variables and constraints does the actual solver use?**  
   Each eligible buyer bid has a binary selection variable (`select[i]`) and an integer allocated quantity variable (`alloc_grams[i]`). Constraints enforce: `sum(alloc_grams) <= available_quantity_grams`, `min_acceptable_grams <= alloc_grams[i] <= requested_quantity_grams` when `select[i] == 1`, `bid_price_paise_per_kg >= listing.floor_price_paise_per_kg`, and `estimated_collection_at <= spoilage_deadline_at`.

5. **How do Revenue-First and Rescue-First differ?**  
   - **Revenue-First:** Maximizes farmer net farm-gate proceeds (`bid_price * allocated_kg`).  
   - **Rescue-First:** Maximizes total kilograms rescued before spoilage, breaking ties by revenue.

6. **Why MongoDB?**  
   PolamRaksha uses MongoDB (replica set) with `pymongo.AsyncMongoClient`, Pydantic v2 document models, schema/index migrations, and multi-document ACID transactions (`run_in_transaction`) for auction bidding, allocation approval, and cancellation recovery.

7. **How are inventory race conditions prevented?**  
   Critical state transitions execute inside MongoDB replica set transactions (`run_in_transaction`) combined with optimistic version checks (`atomic_update_with_version` incrementing `version`).

8. **How are bid revisions preserved?**  
   Each bid revision is stored as an immutable `BidRevision` document with an incrementing `revision_number`; prior revisions are marked `is_active: False` rather than overwritten.

9. **How does auction soft closing work?**  
   Bids placed near `ends_at` can extend the closing window up to the hard `bidding_hard_close_at` boundary computed from the listing's spoilage deadline, ensuring bidding never eats into collection time.

10. **How does cancellation recovery work?**  
    When a buyer cancels an order (`POST /orders/{id}/cancel`), only that order's quantity is released inside a transaction, the buyer's reliability score is updated, and eligible standby buyers (`standby_until` still valid) are evaluated via OR-Tools to create recovery allocations requiring fresh buyer confirmation—without extending the original spoilage deadline.

11. **How does farmer approval differ from buyer confirmation?**  
    Farmer approval (`POST /allocations/{run_id}/approve`) commits inventory and creates `PENDING_CONFIRMATION` orders. Buyer confirmation (`POST /orders/{id}/confirm`) is a separate step where each selected buyer confirms pickup within `buyer_confirmation_deadline_at`.

12. **How does IVR connect to the same marketplace?**  
    Exotel Passthru/Switchcase webhooks hit the restricted gateway (`app.exotel_gateway:8001`), which calls the same `create_produce_listing` service used by the web and operator channels, creating real `ProduceListing` and `Auction` documents in MongoDB.

13. **How does operator authorization work?**  
    Operators can only act for farmers with an active, non-revoked `AssistedAccessRelationship` (`is_active: True, revoked_at: None`). Sensitive actions (onboarding, listing creation, reserve edit, allocation approval/rejection) record `acting_as_farmer_id` and operator-recorded consent evidence (`IN_PERSON_VERBAL`, `KEYPAD_PIN`, or `SIGNED_FORM`) in `AUDIT_EVENTS`.

14. **How is farmer privacy protected?**  
    Public listings, open auctions, and public map points expose only approximate location labels/coordinates. Exact pickup addresses and phone numbers are returned only to the owner farmer, an active assigned operator, or a buyer with an order on that listing.

15. **Who pays transportation costs?**  
    Buyers arrange and pay for farm-gate transportation separately (`BUYER_PICKUP`). `₹0` transportation cost is deducted from farmer proceeds.

16. **How are payments handled?**  
    Payments occur directly between buyer and farmer via Cash or UPI. The platform records self-reported payment acknowledgements (`POST /orders/{id}/payment-ack`) and does not claim independent bank/payment-gateway verification.

17. **What happens when no eligible buyer exists?**  
    The solver returns `INFEASIBLE` / empty allocations without committing inventory. The farmer can lower the reserve price (if uncommitted), wait for new bids before closure, or cancel uncommitted quantity.

18. **What happens when the collection deadline expires?**  
    The background worker transitions expired uncommitted listings to `EXPIRED` and unconfirmed orders to `EXPIRED`, releasing inventory cleanly without fabricating sales.

19. **What are the current infrastructure limitations?**  
    Local MVP uses `OTP_PROVIDER=local_dev`, single-process WebSocket outbox polling, and ngrok tunneling to the local restricted Exotel gateway pending TRAI DLT SMS registration and cloud deployment.

20. **What is the future scaling plan?**  
    Enable `OTP_PROVIDER=exotel_sms` after DLT approval, deploy FastAPI + worker + MongoDB Atlas + Cloudflare R2 object storage, and re-enable personalized dynamic Telugu TTS audio (`IVR_ADVANCED_FEATURES_ENABLED=true`).
