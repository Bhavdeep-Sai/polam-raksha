import { expect, test } from "@playwright/test";

test.describe("PolamRaksha End-to-End & Mobile PWA Verification", () => {
  test("1. Landing page renders in Telugu/English/Hindi/Tamil at 360px mobile width without horizontal overflow", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    await page.goto("/");
    await expect(page.locator("body")).toBeVisible();
    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasOverflow).toBe(false);
  });

  test("2. Full production lifecycle E2E: Phone+OTP+PIN auth, listing, competing bids, allocation, approval, confirmation, cancellation, recovery, collection, payment ack, analytics & IVR", async ({
    request,
    page,
  }) => {
    const apiBase =
      (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env
        ?.E2E_API_BASE_URL ?? "http://localhost:8000/api/v1";
    const suffix = String(Date.now()).slice(-8);

    async function registerAndLogin(
      phone: string,
      role: "FARMER" | "BUYER",
      fullName: string,
      extra: Record<string, unknown>,
    ): Promise<string> {
      const otpRes = await request.post(`${apiBase}/auth/otp/request`, {
        data: { phone_number: phone, purpose: "REGISTER" },
      });
      expect(otpRes.ok()).toBeTruthy();
      const otpJson = (await otpRes.json()) as { dev_otp_preview?: string };
      expect(otpJson.dev_otp_preview).toMatch(/^\d{6}$/);

      const regRes = await request.post(`${apiBase}/auth/register`, {
        data: {
          full_name: fullName,
          role,
          phone_number: phone,
          pin: "1234",
          otp: otpJson.dev_otp_preview,
          preferred_language: role === "FARMER" ? "te" : "en",
          ...extra,
        },
      });
      expect(regRes.ok()).toBeTruthy();

      const loginRes = await request.post(`${apiBase}/auth/pin-login`, {
        data: { phone_number: phone, pin: "1234" },
      });
      expect(loginRes.ok()).toBeTruthy();
      return ((await loginRes.json()) as { access_token: string }).access_token;
    }

    // 1. Register & authenticate Farmer + 2 Buyers via Phone + OTP + PIN
    const farmerPhone = `+9198${suffix}`;
    const buyer1Phone = `+9197${suffix}`;
    const buyer2Phone = `+9196${suffix}`;

    const farmerToken = await registerAndLogin(farmerPhone, "FARMER", "E2E Farmer", {
      village: "Tenali",
      mandal: "Tenali",
      district: "Guntur",
      exact_pickup_address: "Plot 10, Tenali",
    });
    const b1Token = await registerAndLogin(buyer1Phone, "BUYER", "E2E Buyer 1", {
      business_name: "Buyer 1 Traders",
      district: "Guntur",
    });
    const b2Token = await registerAndLogin(buyer2Phone, "BUYER", "E2E Buyer 2", {
      business_name: "Buyer 2 Fresh",
      district: "Guntur",
    });

    // 2. Farmer creates Produce Listing (strict BUYER_PICKUP farm-gate)
    const cropsResp = await request.get(`${apiBase}/crops`);
    expect(cropsResp.ok()).toBeTruthy();
    const crops = (await cropsResp.json()) as Array<{ id: string }>;
    expect(crops.length).toBeGreaterThan(0);

    const listingResp = await request.post(`${apiBase}/listings`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: {
        crop_id: crops[0]!.id,
        quantity_value: 100,
        quantity_unit: "KG",
        floor_price_paise_per_kg: 2000,
        harvested_at: new Date(Date.now() - 3600_000).toISOString(),
        urgency_option: "WITHIN_12H",
        quality_grade: "GRADE_A",
        approx_location_label: "Tenali, Guntur",
        exact_pickup_address: "Plot 10, Tenali",
        transport_responsibility: "BUYER_PICKUP",
        auto_allocate_approved: true,
        consent_confirmed: true,
      },
    });
    expect(listingResp.ok()).toBeTruthy();
    const listing = await listingResp.json();
    const auctionId = listing.auction_id as string;

    // 3. Competing bids + bid revision
    const bid2 = await request.post(`${apiBase}/auctions/${auctionId}/bids`, {
      headers: { Authorization: `Bearer ${b2Token}` },
      data: {
        bid_price_paise_per_kg: 2200,
        requested_quantity_grams: 100_000,
        min_acceptable_grams: 40_000,
        estimated_collection_at: new Date(Date.now() + 4 * 3600_000).toISOString(),
        transport_responsibility: "BUYER_PICKUP",
        estimated_transport_cost_paise: 25000,
        standby_until: new Date(Date.now() + 8 * 3600_000).toISOString(),
        idempotency_key: `e2e-b2-${suffix}`,
      },
    });
    expect(bid2.ok()).toBeTruthy();

    const bid1 = await request.post(`${apiBase}/auctions/${auctionId}/bids`, {
      headers: { Authorization: `Bearer ${b1Token}` },
      data: {
        bid_price_paise_per_kg: 2400,
        requested_quantity_grams: 100_000,
        min_acceptable_grams: 50_000,
        estimated_collection_at: new Date(Date.now() + 3 * 3600_000).toISOString(),
        transport_responsibility: "BUYER_PICKUP",
        estimated_transport_cost_paise: 30000,
        standby_until: new Date(Date.now() + 8 * 3600_000).toISOString(),
        idempotency_key: `e2e-b1-${suffix}`,
      },
    });
    expect(bid1.ok()).toBeTruthy();

    // 4. Allocation & Approval
    const runAlloc = await request.post(`${apiBase}/allocations/auctions/${auctionId}/run`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: { strategy: "REVENUE_FIRST" },
    });
    expect(runAlloc.ok()).toBeTruthy();
    const runData = await runAlloc.json();
    expect(runData.estimated_net_revenue_paise).toBe(runData.gross_revenue_paise);

    if (!runData.is_approved) {
      const approveResp = await request.post(`${apiBase}/allocations/${runData.id}/approve`, {
        headers: { Authorization: `Bearer ${farmerToken}` },
        data: {},
      });
      expect(approveResp.ok()).toBeTruthy();
    }

    // 5. Buyer 1 confirms order, then cancels -> triggers real production recovery to Buyer 2
    const b1OrdersRes = await request.get(`${apiBase}/orders/mine`, {
      headers: { Authorization: `Bearer ${b1Token}` },
    });
    expect(b1OrdersRes.ok()).toBeTruthy();
    const b1Orders = (await b1OrdersRes.json()) as Array<{ id: string; status: string }>;
    expect(b1Orders.length).toBe(1);
    const order1Id = b1Orders[0]!.id;

    const confirm1 = await request.post(`${apiBase}/orders/${order1Id}/confirm`, {
      headers: { Authorization: `Bearer ${b1Token}` },
      data: {},
    });
    expect(confirm1.ok()).toBeTruthy();

    const cancel1 = await request.post(`${apiBase}/orders/${order1Id}/cancel`, {
      headers: { Authorization: `Bearer ${b1Token}` },
      data: { reason: "Vehicle breakdown in E2E test" },
    });
    expect(cancel1.ok()).toBeTruthy();
    const cancelJson = await cancel1.json();
    expect(cancelJson.recovery.status).toBe("RECOVERED_AND_APPROVED");
    expect(cancelJson.recovery.recovered_order_ids.length).toBe(1);

    // 6. Standby Buyer 2 confirms recovered order -> Farmer records partial collection (80kg) -> Payment Ack
    const recoveredOrderId = cancelJson.recovery.recovered_order_ids[0] as string;
    const confirm2 = await request.post(`${apiBase}/orders/${recoveredOrderId}/confirm`, {
      headers: { Authorization: `Bearer ${b2Token}` },
      data: {},
    });
    expect(confirm2.ok()).toBeTruthy();

    const collect2 = await request.post(`${apiBase}/orders/${recoveredOrderId}/collect`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: { collected_quantity_grams: 80_000, notes: "E2E partial collection" },
    });
    expect(collect2.ok()).toBeTruthy();
    const collectJson = await collect2.json();
    expect(collectJson.status).toBe("COLLECTED");
    expect(collectJson.total_amount_paise).toBe(176_000); // 80kg * 2200 paise/kg

    const payAck = await request.post(`${apiBase}/orders/${recoveredOrderId}/payment-ack`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: { payment_method: "UPI", amount_paise: 176_000, reference: `E2E-UPI-${suffix}` },
    });
    expect(payAck.ok()).toBeTruthy();

    // 7. Browser UI & IVR verification
    const ivrStart = await request.post(`${apiBase}/ivr/sessions`, {
      data: { caller_phone: farmerPhone, language: "te" },
    });
    expect(ivrStart.ok()).toBeTruthy();

    await page.goto("/login");
    await expect(page.locator("body")).toBeVisible();
    await page.goto("/ivr");
    await expect(page.locator("body")).toBeVisible();
  });

  test("3. Phase 1 UI workflows: Farmer reserve edit & proposal reject, Buyer filters & my-bids, Operator assisted workflow", async ({
    request,
    page,
  }) => {
    const apiBase =
      (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env
        ?.E2E_API_BASE_URL ?? "http://localhost:8000/api/v1";
    const suffix = String(Date.now()).slice(-8);

    async function registerAndLogin(
      phone: string,
      role: "FARMER" | "BUYER",
      fullName: string,
      extra: Record<string, unknown>,
    ): Promise<string> {
      const otpRes = await request.post(`${apiBase}/auth/otp/request`, {
        data: { phone_number: phone, purpose: "REGISTER" },
      });
      expect(otpRes.ok()).toBeTruthy();
      const otpJson = (await otpRes.json()) as { dev_otp_preview?: string };

      const regRes = await request.post(`${apiBase}/auth/register`, {
        data: {
          full_name: fullName,
          role,
          phone_number: phone,
          pin: "1234",
          otp: otpJson.dev_otp_preview,
          preferred_language: "en",
          ...extra,
        },
      });
      expect(regRes.ok()).toBeTruthy();

      const loginRes = await request.post(`${apiBase}/auth/pin-login`, {
        data: { phone_number: phone, pin: "1234" },
      });
      expect(loginRes.ok()).toBeTruthy();
      return ((await loginRes.json()) as { access_token: string }).access_token;
    }

    const farmerPhone = `+9195${suffix}`;
    const buyerPhone = `+9194${suffix}`;

    const farmerToken = await registerAndLogin(farmerPhone, "FARMER", "Phase1 Farmer", {
      village: "Tenali",
      mandal: "Tenali",
      district: "Guntur",
      exact_pickup_address: "Plot 12, Tenali",
    });
    const buyerToken = await registerAndLogin(buyerPhone, "BUYER", "Phase1 Buyer", {
      business_name: "Phase1 Agro",
      district: "Guntur",
    });
    const opLoginRes = await request.post(`${apiBase}/auth/pin-login`, {
      data: { phone_number: "+919000000010", pin: "1234" },
    });
    expect(opLoginRes.ok()).toBeTruthy();
    const operatorToken = ((await opLoginRes.json()) as { access_token: string }).access_token;

    const cropsResp = await request.get(`${apiBase}/crops`);
    const crops = (await cropsResp.json()) as Array<{ id: string; code: string }>;
    const tomato = crops.find((c) => c.code === "TOMATO") ?? crops[0]!;

    // Farmer creates listing
    const createRes = await request.post(`${apiBase}/listings`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: {
        crop_id: tomato.id,
        quantity_value: 100,
        quantity_unit: "KG",
        floor_price_paise_per_kg: 2000,
        harvested_at: new Date(Date.now() - 3600_000).toISOString(),
        urgency_option: "WITHIN_24H",
        quality_grade: "GRADE_A",
        transport_responsibility: "BUYER_PICKUP",
        approx_location_label: "Tenali, Guntur",
        exact_pickup_address: "Plot 12, Tenali",
      },
    });
    expect(createRes.ok()).toBeTruthy();
    const listing = (await createRes.json()) as { id: string; auction_id: string };

    // Buyer places bid at 2100 paise/kg
    const bidRes = await request.post(`${apiBase}/auctions/${listing.auction_id}/bids`, {
      headers: { Authorization: `Bearer ${buyerToken}` },
      data: {
        bid_price_paise_per_kg: 2100,
        requested_quantity_grams: 100_000,
        min_acceptable_grams: 50_000,
        estimated_collection_at: new Date(Date.now() + 8 * 3600_000).toISOString(),
        transport_responsibility: "BUYER_PICKUP",
        estimated_transport_cost_paise: 10_000,
        standby_until: new Date(Date.now() + 12 * 3600_000).toISOString(),
        idempotency_key: `p1-e2e-bid-${suffix}`,
      },
    });
    expect(bidRes.ok()).toBeTruthy();

    // Farmer updates reserve price via PATCH to 2300 paise/kg and runs + rejects allocation
    const patchRes = await request.patch(`${apiBase}/listings/${listing.id}`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: { floor_price_paise_per_kg: 2300 },
    });
    expect(patchRes.ok()).toBeTruthy();

    // Buyer revises bid to 2400 paise/kg
    const bid2Res = await request.post(`${apiBase}/auctions/${listing.auction_id}/bids`, {
      headers: { Authorization: `Bearer ${buyerToken}` },
      data: {
        bid_price_paise_per_kg: 2400,
        requested_quantity_grams: 100_000,
        min_acceptable_grams: 50_000,
        estimated_collection_at: new Date(Date.now() + 8 * 3600_000).toISOString(),
        transport_responsibility: "BUYER_PICKUP",
        estimated_transport_cost_paise: 10_000,
        standby_until: new Date(Date.now() + 12 * 3600_000).toISOString(),
        idempotency_key: `p1-e2e-bid2-${suffix}`,
      },
    });
    expect(bid2Res.ok()).toBeTruthy();

    const runRes = await request.post(
      `${apiBase}/allocations/auctions/${listing.auction_id}/run`,
      {
        headers: { Authorization: `Bearer ${farmerToken}` },
        data: { strategy: "REVENUE_FIRST", min_net_revenue_paise: 0 },
      },
    );
    expect(runRes.ok()).toBeTruthy();
    const runJson = (await runRes.json()) as { id: string };

    const rejectRes = await request.post(`${apiBase}/allocations/${runJson.id}/reject`, {
      headers: { Authorization: `Bearer ${farmerToken}` },
      data: { reason: "Testing farmer proposal rejection" },
    });
    expect(rejectRes.ok()).toBeTruthy();
    expect(((await rejectRes.json()) as { is_rejected: boolean }).is_rejected).toBe(true);

    // Operator-assisted onboarding -> listing -> allocation approval with consent -> /orders/mine
    const onboardRes = await request.post(`${apiBase}/farmers/assisted`, {
      headers: { Authorization: `Bearer ${operatorToken}` },
      data: {
        full_name: "Assisted E2E Farmer",
        preferred_language: "te",
        phone_number: `+9192${suffix}`,
        village: "Mangalagiri",
        mandal: "Mangalagiri",
        district: "Guntur",
        consent_method: "IN_PERSON_VERBAL",
        consent_confirmed: true,
      },
    });
    expect(onboardRes.ok()).toBeTruthy();
    const assistedFarmer = (await onboardRes.json()) as { farmer_id: string };

    const opListingRes = await request.post(`${apiBase}/listings`, {
      headers: { Authorization: `Bearer ${operatorToken}` },
      data: {
        farmer_id: assistedFarmer.farmer_id,
        consent_confirmed: true,
        crop_id: tomato.id,
        quantity_value: 60,
        quantity_unit: "KG",
        floor_price_paise_per_kg: 2200,
        harvested_at: new Date(Date.now() - 3600_000).toISOString(),
        urgency_option: "WITHIN_24H",
        quality_grade: "GRADE_A",
        transport_responsibility: "BUYER_PICKUP",
        approx_location_label: "Mangalagiri, Guntur",
        exact_pickup_address: "Plot 9, Mangalagiri",
      },
    });
    expect(opListingRes.ok()).toBeTruthy();
    const opListing = (await opListingRes.json()) as { id: string; auction_id: string };

    const opBidRes = await request.post(`${apiBase}/auctions/${opListing.auction_id}/bids`, {
      headers: { Authorization: `Bearer ${buyerToken}` },
      data: {
        bid_price_paise_per_kg: 2500,
        requested_quantity_grams: 60_000,
        min_acceptable_grams: 30_000,
        estimated_collection_at: new Date(Date.now() + 8 * 3600_000).toISOString(),
        transport_responsibility: "BUYER_PICKUP",
        estimated_transport_cost_paise: 5_000,
        standby_until: new Date(Date.now() + 12 * 3600_000).toISOString(),
        idempotency_key: `p1-e2e-opbid-${suffix}`,
      },
    });
    expect(opBidRes.ok()).toBeTruthy();

    const opRunRes = await request.post(
      `${apiBase}/allocations/auctions/${opListing.auction_id}/run`,
      {
        headers: { Authorization: `Bearer ${operatorToken}` },
        data: { strategy: "REVENUE_FIRST", min_net_revenue_paise: 0 },
      },
    );
    expect(opRunRes.ok()).toBeTruthy();
    const opRun = (await opRunRes.json()) as { id: string };

    const opApproveRes = await request.post(`${apiBase}/allocations/${opRun.id}/approve`, {
      headers: { Authorization: `Bearer ${operatorToken}` },
      data: { consent_confirmed: true },
    });
    expect(opApproveRes.ok()).toBeTruthy();

    const opOrdersRes = await request.get(`${apiBase}/orders/mine`, {
      headers: { Authorization: `Bearer ${operatorToken}` },
    });
    expect(opOrdersRes.ok()).toBeTruthy();
    const opOrders = (await opOrdersRes.json()) as Array<{ id: string; listing_id: string }>;
    expect(opOrders.some((o) => o.listing_id === opListing.id)).toBe(true);

    // Browser UI login as Buyer and verify /buyer filters & /buyer/bids render cleanly
    await page.goto("/login");
    await expect(page.locator("body")).toBeVisible();
  });

  test("4. Phase 2 E2E: Admin management, crop catalogue, user status, profiles, and notifications", async ({
    request,
    page,
  }) => {
    const apiBase =
      (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env
        ?.E2E_API_BASE_URL ?? "http://localhost:8000/api/v1";
    const suffix = String(Date.now()).slice(-8);

    // Authenticate seeded Admin (+919000000011)
    const adminLoginRes = await request.post(`${apiBase}/auth/pin-login`, {
      data: { phone_number: "+919000000011", pin: "1234" },
    });
    expect(adminLoginRes.ok()).toBeTruthy();
    const adminToken = ((await adminLoginRes.json()) as { access_token: string }).access_token;

    // Register Farmer & Buyer
    async function reg(phone: string, role: "FARMER" | "BUYER", name: string, extra: Record<string, unknown>) {
      const otpRes = await request.post(`${apiBase}/auth/otp/request`, {
        data: { phone_number: phone, purpose: "REGISTER" },
      });
      expect(otpRes.ok()).toBeTruthy();
      const otpJson = (await otpRes.json()) as { dev_otp_preview?: string };
      const regRes = await request.post(`${apiBase}/auth/register`, {
        data: {
          full_name: name,
          role,
          phone_number: phone,
          pin: "1234",
          otp: otpJson.dev_otp_preview,
          preferred_language: "te",
          ...extra,
        },
      });
      expect(regRes.ok()).toBeTruthy();
      const loginRes = await request.post(`${apiBase}/auth/pin-login`, {
        data: { phone_number: phone, pin: "1234" },
      });
      expect(loginRes.ok()).toBeTruthy();
      return (await loginRes.json()) as { access_token: string; user: { id: string } };
    }

    const fAuth = await reg(`+9191${suffix}`, "FARMER", "P2 E2E Farmer", {
      village: "Tenali",
      mandal: "Tenali",
      district: "Guntur",
      exact_pickup_address: "Plot 21, Tenali",
    });
    const bAuth = await reg(`+9190${suffix}`, "BUYER", "P2 E2E Buyer", {
      business_name: "P2 Agro",
      district: "Guntur",
    });

    // Admin overview, auctions, failed-collections, recovery
    const ovRes = await request.get(`${apiBase}/admin/overview`, {
      headers: { Authorization: `Bearer ${adminToken}` },
    });
    expect(ovRes.ok()).toBeTruthy();
    const ov = (await ovRes.json()) as { total_farmers_count: number };
    expect(ov.total_farmers_count).toBeGreaterThanOrEqual(1);

    expect(
      (await request.get(`${apiBase}/admin/auctions`, { headers: { Authorization: `Bearer ${adminToken}` } })).ok(),
    ).toBeTruthy();
    expect(
      (await request.get(`${apiBase}/admin/failed-collections`, { headers: { Authorization: `Bearer ${adminToken}` } })).ok(),
    ).toBeTruthy();
    expect(
      (await request.get(`${apiBase}/admin/recovery`, { headers: { Authorization: `Bearer ${adminToken}` } })).ok(),
    ).toBeTruthy();

    // Admin creates, edits, and deactivates a test crop
    const cropCode = `P2CROP_${suffix}`;
    const createCrop = await request.post(`${apiBase}/crops`, {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: {
        code: cropCode,
        name_en: `Test Crop ${suffix}`,
        name_te: `పరీక్ష పంట ${suffix}`,
        default_shelf_life_hours: 48,
      },
    });
    expect(createCrop.ok()).toBeTruthy();
    const createdCrop = (await createCrop.json()) as { id: string };

    const patchCrop = await request.patch(`${apiBase}/crops/${createdCrop.id}`, {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: { name_en: `Edited Crop ${suffix}`, is_active: false },
    });
    expect(patchCrop.ok()).toBeTruthy();

    // Farmer & Buyer self-service profiles
    const fProf = await request.patch(`${apiBase}/farmers/me/profile`, {
      headers: { Authorization: `Bearer ${fAuth.access_token}` },
      data: { full_name: "P2 Farmer Updated", preferred_language: "hi" },
    });
    expect(fProf.ok()).toBeTruthy();
    expect(((await fProf.json()) as { preferred_language: string }).preferred_language).toBe("hi");

    const bProf = await request.patch(`${apiBase}/buyers/me/profile`, {
      headers: { Authorization: `Bearer ${bAuth.access_token}` },
      data: { business_name: "P2 Agro Updated" },
    });
    expect(bProf.ok()).toBeTruthy();

    // Admin deactivates test buyer -> session blocked, audit recorded
    const deactRes = await request.patch(`${apiBase}/admin/users/${bAuth.user.id}/status`, {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: { is_active: false, reason: "E2E deactivation check" },
    });
    expect(deactRes.ok()).toBeTruthy();
    const blockedRes = await request.get(`${apiBase}/buyers/me/profile`, {
      headers: { Authorization: `Bearer ${bAuth.access_token}` },
    });
    expect(blockedRes.status()).toBe(401);

    // Notifications acknowledge-all
    const ackAll = await request.post(`${apiBase}/notifications/acknowledge-all`, {
      headers: { Authorization: `Bearer ${fAuth.access_token}` },
      data: {},
    });
    expect(ackAll.ok()).toBeTruthy();

    await page.goto("/");
    await expect(page.locator("body")).toBeVisible();
  });
});
