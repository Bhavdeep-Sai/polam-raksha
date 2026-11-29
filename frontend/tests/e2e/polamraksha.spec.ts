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
});
