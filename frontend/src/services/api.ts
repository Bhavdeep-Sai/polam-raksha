import { env } from "@/lib/env";
import type { components } from "@/types/api";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type OtpRequestPayload = components["schemas"]["OtpRequestPayload"];
export type OtpRequestResponse = components["schemas"]["OtpRequestResponse"];
export type OtpVerifyPayload = components["schemas"]["OtpVerifyPayload"];
export type OtpVerifyResponse = components["schemas"]["OtpVerifyResponse"];
export type PinLoginRequest = components["schemas"]["PinLoginRequest"];
export type TokenResponse = components["schemas"]["TokenResponse"];
export type UserSummary = components["schemas"]["UserSummary"];
export type LogoutResponse = components["schemas"]["LogoutResponse"];
export interface CropMetadataFields {
  crop_code?: string | null;
  crop_name_en?: string | null;
  crop_name_te?: string | null;
  crop_name_hi?: string | null;
  crop_name_ta?: string | null;
}

export type PublicListingResponse = components["schemas"]["PublicListingResponse"] &
  CropMetadataFields;
export type FarmerListingDetailResponse = components["schemas"]["FarmerListingDetailResponse"] &
  CropMetadataFields;
export type CropCatalogItem = Omit<
  components["schemas"]["CropCatalogItem"],
  "is_active"
> & {
  name_hi?: string | null;
  name_ta?: string | null;
  is_active?: boolean;
};
export interface CreateCropRequest {
  code: string;
  name_en: string;
  name_te: string;
  name_hi?: string | null;
  name_ta?: string | null;
  unit_label_en?: string;
  unit_label_te?: string;
  default_shelf_life_hours: number;
}
export interface UpdateCropRequest {
  name_en?: string;
  name_te?: string;
  name_hi?: string | null;
  name_ta?: string | null;
  unit_label_en?: string;
  unit_label_te?: string;
  default_shelf_life_hours?: number;
  is_active?: boolean;
}
export type SchedulePreviewRequest = components["schemas"]["SchedulePreviewRequest"];
export type SchedulePreviewResponse = components["schemas"]["SchedulePreviewResponse"];
export type CreateListingRequest = components["schemas"]["CreateListingRequest"];
export type UpdateListingRequest = components["schemas"]["UpdateListingRequest"];
export type FarmerPrivateProfileResponse = components["schemas"]["FarmerPrivateProfileResponse"];
export type AssistedFarmerOnboardRequest = components["schemas"]["AssistedFarmerOnboardRequest"];
export type AssistedFarmerSummary = components["schemas"]["AssistedFarmerSummary"];
export type OperatorAssistedOverviewResponse =
  components["schemas"]["OperatorAssistedOverviewResponse"];
export type AuctionDetailResponse = components["schemas"]["AuctionDetailResponse"] &
  CropMetadataFields & {
    crop_id?: string | null;
  };
export type BidRevisionPublicResponse = components["schemas"]["BidRevisionPublicResponse"];
export type PlaceBidRequest = components["schemas"]["PlaceBidRequest"];
export type AllocationRunResponse = components["schemas"]["AllocationRunResponse"] & {
  is_rejected?: boolean;
  rejected_at?: string | null;
  rejection_reason?: string | null;
};
export type RunAllocationRequest = components["schemas"]["RunAllocationRequest"];
export interface ApproveAllocationRequest {
  consent_confirmed?: boolean;
}
export interface RejectAllocationRequest {
  reason?: string;
  consent_confirmed?: boolean;
}
export interface AuctionFilterParams {
  crop_code?: string;
  q?: string;
  max_price_paise?: number;
  min_qty_grams?: number;
  status_filter?: string;
  limit?: number;
  offset?: number;
}
export interface BuyerBidSummaryResponse extends CropMetadataFields {
  auction_id: string;
  listing_id: string;
  approx_location_label: string;
  auction_status: string;
  auction_ends_at: string;
  spoilage_deadline_at: string;
  available_quantity_grams: number;
  current_reserve_paise_per_kg: number;
  latest_bid: BidRevisionPublicResponse;
  revisions: BidRevisionPublicResponse[];
  is_eligible_for_reserve: boolean;
  allocation_outcome: string;
  order_id: string | null;
  order_status: string | null;
  allocated_quantity_grams: number | null;
}
export type IvrSessionResponse = components["schemas"]["IvrSessionResponse"];
export type StartIvrSessionRequest = components["schemas"]["StartIvrSessionRequest"];
export type DtmfInputRequest = components["schemas"]["DtmfInputRequest"];
export type ListingReceiptResponse = components["schemas"]["ListingReceiptResponse"];
export type MapPointResponse = components["schemas"]["MapPointResponse"];
export type MarketPriceResponse = components["schemas"]["MarketPriceResponse"];
export type NotificationResponse = components["schemas"]["NotificationResponse"];
export type AdminOperationalOverview = components["schemas"]["AdminOperationalOverview"] & {
  total_farmers_count?: number;
  total_buyers_count?: number;
  verified_buyers_count?: number;
  active_operators_count?: number;
  active_listings_count?: number;
  pending_allocation_approvals_count?: number;
  confirmed_orders_count?: number;
  completed_collections_count?: number;
  total_collected_grams?: number;
  estimated_farmer_revenue_paise?: number;
  reported_payments_paise?: number;
};
export interface AdminAuctionSummary extends CropMetadataFields {
  id: string;
  listing_id: string;
  farmer_id: string;
  farmer_name: string;
  crop_id: string;
  total_quantity_grams: number;
  available_quantity_grams: number;
  min_bid_paise_per_kg: number;
  bids_count: number;
  status: string;
  starts_at: string;
  ends_at: string;
  collection_deadline_at: string;
  allocation_status: string;
  order_ids: string[];
  is_simulated: boolean;
}
export interface AdminFailedCollectionSummary extends CropMetadataFields {
  order_id: string;
  listing_id: string;
  farmer_id: string;
  farmer_name: string;
  buyer_id: string;
  buyer_name: string;
  affected_quantity_grams: number;
  pickup_deadline_at: string;
  failure_timestamp: string;
  failure_classification: string;
  failure_reason: string | null;
  payment_status: string;
  recovery_eligible: boolean;
  recovery_status: string;
}
export interface AdminRecoverySummary extends CropMetadataFields {
  original_order_id: string;
  original_allocation_id: string;
  listing_id: string;
  farmer_name: string;
  affected_quantity_grams: number;
  recovery_trigger: string;
  remaining_collection_deadline_at: string;
  standby_buyers_count: number;
  recovery_allocation_runs_count: number;
  farmer_approval_status: string;
  buyer_confirmation_status: string;
  recovered_quantity_grams: number;
  remaining_unallocated_grams: number;
  final_outcome: string;
  created_at: string;
}
export interface FarmerSelfProfileResponse {
  farmer_id: string;
  full_name: string;
  preferred_language: string;
  phone_number: string | null;
  village: string;
  mandal: string;
  district: string;
  state: string;
  exact_pickup_address: string;
  location_consent_given: boolean;
}
export interface FarmerSelfProfileUpdateRequest {
  full_name?: string;
  preferred_language?: "te" | "en" | "hi" | "ta";
  village?: string;
  mandal?: string;
  district?: string;
  state?: string;
  exact_pickup_address?: string;
  location_consent_given?: boolean;
}
export interface BuyerSelfProfileResponse {
  buyer_id: string;
  full_name: string;
  preferred_language: string;
  phone_number: string | null;
  business_name: string;
  buyer_type: string;
  district: string;
  state: string;
  gstin: string | null;
  verification_status: string;
  is_restricted: boolean;
  reliability_score: number;
  is_active: boolean;
}
export interface BuyerSelfProfileUpdateRequest {
  full_name?: string;
  preferred_language?: "te" | "en" | "hi" | "ta";
  business_name?: string;
  buyer_type?: string;
  district?: string;
  state?: string;
  gstin?: string | null;
}
export type AdminUserSummary = components["schemas"]["AdminUserSummary"];
export type OperatorPermissionSummary = components["schemas"]["OperatorPermissionSummary"];
export type DisputeCaseSummary = components["schemas"]["DisputeCaseSummary"];
export type AuditEventSummary = components["schemas"]["AuditEventSummary"] & {
  actor_name?: string | null;
  actor_role?: string | null;
  farmer_name?: string | null;
};
export type ImpactAnalyticsResponse = components["schemas"]["ImpactAnalyticsResponse"];
export type VerifyBuyerRequest = components["schemas"]["VerifyBuyerRequest"];
export type UpdateUserStatusRequest = components["schemas"]["UpdateUserStatusRequest"];
export type ResolveDisputeRequest = components["schemas"]["ResolveDisputeRequest"];
export type OrderStatus =
  | "PENDING_CONFIRMATION"
  | "CONFIRMED"
  | "IN_TRANSIT"
  | "COLLECTED"
  | "CANCELLED_BY_BUYER"
  | "RECOVERED"
  | "EXPIRED";

export interface OrderSummaryResponse extends CropMetadataFields {
  id: string;
  allocation_id: string;
  listing_id: string;
  farmer_id: string;
  buyer_id: string;
  status: OrderStatus;
  quantity_grams: number;
  unit_price_paise_per_kg: number;
  total_amount_paise: number;
  transport_cost_paise: number;
  pickup_deadline_at: string;
  collected_quantity_grams: number | null;
  payment_method: string | null;
  payment_status: string;
  payment_reported_paise: number;
  payment_reference: string | null;
  payment_acknowledged_at: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  recovered_from_order_id: string | null;
  is_simulated: boolean;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CancelOrderResponse {
  order: OrderSummaryResponse;
  recovery: {
    status: string;
    released_grams: number;
    allocation_run_id: string | null;
    recovered_order_ids: string[];
    message: string;
  } | null;
}

export interface ReliabilityEventItem {
  id: string;
  order_id: string | null;
  event_type: string;
  score_delta: number;
  reason: string;
  created_at: string;
}

export interface BuyerReliabilitySummaryResponse {
  buyer_id: string;
  reliability_score: number;
  completed_orders: number;
  cancelled_orders: number;
  has_sufficient_history: boolean;
  events: ReliabilityEventItem[];
}

export interface CollectOrderRequest {
  collected_quantity_grams: number;
  notes?: string;
}

export interface CancelOrderRequest {
  reason: string;
}

export interface PaymentAckRequest {
  payment_method: "CASH" | "UPI" | "OTHER";
  amount_paise: number;
  reference?: string;
  notes?: string;
}

export interface DisputeOrderRequest {
  reason: string;
}
export interface AuctionEventEnvelope {
  event_id: string;
  event_type: string;
  auction_id: string;
  server_timestamp: string;
  entity_version: number;
  payload: Record<string, unknown>;
}
export type UserRole = UserSummary["role"];

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const API_V1_BASE = `${env.VITE_API_BASE_URL.replace(/\/$/, "")}/api/v1`;

// Access token is kept strictly in memory (never localStorage).
let inMemoryAccessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };

  if (inMemoryAccessToken) {
    headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }

  const csrfToken = readCookie("polam_csrf_token");
  if (csrfToken && !headers["X-CSRF-Token"]) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const response = await fetch(`${API_V1_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });

  if (!response.ok) {
    let code = "http_error";
    let message = `Request failed with status ${response.status}`;
    try {
      const body = (await response.json()) as {
        error?: { code?: string; message?: string };
      };
      if (body.error?.code) code = body.error.code;
      if (body.error?.message) message = body.error.message;
    } catch {
      // Preserve fallback status message when body is not JSON.
    }
    throw new ApiError(response.status, code, message);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: (): Promise<HealthResponse> => request<HealthResponse>("/health"),
  getReadiness: (): Promise<ReadinessResponse> => request<ReadinessResponse>("/ready"),

  requestOtp: (payload: OtpRequestPayload): Promise<OtpRequestResponse> =>
    request<OtpRequestResponse>("/auth/otp/request", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  verifyOtp: (payload: OtpVerifyPayload): Promise<OtpVerifyResponse> =>
    request<OtpVerifyResponse>("/auth/otp/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  register: (payload: RegisterRequest): Promise<UserSummary> =>
    request<UserSummary>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  pinLogin: async (payload: PinLoginRequest): Promise<TokenResponse> => {
    const res = await request<TokenResponse>("/auth/pin-login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setAccessToken(res.access_token);
    return res;
  },

  refresh: async (): Promise<TokenResponse> => {
    const res = await request<TokenResponse>("/auth/refresh", {
      method: "POST",
      body: JSON.stringify({}),
    });
    setAccessToken(res.access_token);
    return res;
  },

  logout: async (): Promise<LogoutResponse> => {
    try {
      return await request<LogoutResponse>("/auth/logout", {
        method: "POST",
        body: JSON.stringify({}),
      });
    } finally {
      setAccessToken(null);
    }
  },

  getMe: (): Promise<UserSummary> => request<UserSummary>("/auth/me"),

  getCrops: (includeInactive = false): Promise<CropCatalogItem[]> =>
    request<CropCatalogItem[]>(includeInactive ? "/crops?include_inactive=true" : "/crops"),

  createCrop: (payload: CreateCropRequest): Promise<CropCatalogItem> =>
    request<CropCatalogItem>("/crops", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCrop: (cropId: string, payload: UpdateCropRequest): Promise<CropCatalogItem> =>
    request<CropCatalogItem>(`/crops/${cropId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getPublicListings: (): Promise<PublicListingResponse[]> =>
    request<PublicListingResponse[]>("/listings"),

  getMyListings: (farmerId?: string): Promise<FarmerListingDetailResponse[]> =>
    request<FarmerListingDetailResponse[]>(
      farmerId ? `/listings/mine?farmer_id=${encodeURIComponent(farmerId)}` : "/listings/mine",
    ),

  previewListingSchedule: (
    payload: SchedulePreviewRequest,
  ): Promise<SchedulePreviewResponse> =>
    request<SchedulePreviewResponse>("/listings/schedule-preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createListing: (payload: CreateListingRequest): Promise<FarmerListingDetailResponse> =>
    request<FarmerListingDetailResponse>("/listings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateListing: (
    listingId: string,
    payload: UpdateListingRequest,
  ): Promise<FarmerListingDetailResponse> =>
    request<FarmerListingDetailResponse>(`/listings/${listingId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  cancelUncommittedListing: (listingId: string): Promise<FarmerListingDetailResponse> =>
    request<FarmerListingDetailResponse>(`/listings/${listingId}/cancel-uncommitted`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  getFarmerPrivateProfile: (farmerId: string): Promise<FarmerPrivateProfileResponse> =>
    request<FarmerPrivateProfileResponse>(`/farmers/${farmerId}/profile`),

  getAssistedOverview: (): Promise<OperatorAssistedOverviewResponse> =>
    request<OperatorAssistedOverviewResponse>("/farmers/assisted"),

  onboardFarmerAssisted: (
    payload: AssistedFarmerOnboardRequest,
  ): Promise<AssistedFarmerSummary> =>
    request<AssistedFarmerSummary>("/farmers/assisted", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getOpenAuctions: (filters?: AuctionFilterParams): Promise<AuctionDetailResponse[]> => {
    const params = new URLSearchParams();
    if (filters?.crop_code) params.set("crop_code", filters.crop_code);
    if (filters?.q) params.set("q", filters.q);
    if (filters?.max_price_paise != null) {
      params.set("max_price_paise", String(filters.max_price_paise));
    }
    if (filters?.min_qty_grams != null) {
      params.set("min_qty_grams", String(filters.min_qty_grams));
    }
    if (filters?.status_filter) params.set("status_filter", filters.status_filter);
    if (filters?.limit != null) params.set("limit", String(filters.limit));
    if (filters?.offset != null) params.set("offset", String(filters.offset));
    const qs = params.toString();
    return request<AuctionDetailResponse[]>(`/auctions${qs ? `?${qs}` : ""}`);
  },

  getMyBids: (): Promise<BuyerBidSummaryResponse[]> =>
    request<BuyerBidSummaryResponse[]>("/auctions/my-bids"),

  getAuctionDetail: (auctionId: string): Promise<AuctionDetailResponse> =>
    request<AuctionDetailResponse>(`/auctions/${auctionId}`),

  placeBid: (
    auctionId: string,
    payload: PlaceBidRequest,
  ): Promise<AuctionDetailResponse> =>
    request<AuctionDetailResponse>(`/auctions/${auctionId}/bids`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAllocation: (
    auctionId: string,
    payload: RunAllocationRequest,
  ): Promise<AllocationRunResponse> =>
    request<AllocationRunResponse>(`/allocations/auctions/${auctionId}/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAuctionAllocations: (auctionId: string): Promise<AllocationRunResponse[]> =>
    request<AllocationRunResponse[]>(`/allocations/auctions/${auctionId}`),

  approveAllocation: (
    runId: string,
    payload?: ApproveAllocationRequest,
  ): Promise<AllocationRunResponse> =>
    request<AllocationRunResponse>(`/allocations/${runId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),

  rejectAllocation: (
    runId: string,
    payload?: RejectAllocationRequest,
  ): Promise<AllocationRunResponse> =>
    request<AllocationRunResponse>(`/allocations/${runId}/reject`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),

  getAdminAllocationRuns: (): Promise<AllocationRunResponse[]> =>
    request<AllocationRunResponse[]>("/allocations/runs"),

  getListingReceipt: (listingId: string): Promise<ListingReceiptResponse> =>
    request<ListingReceiptResponse>(`/listings/${listingId}/receipt`),

  startIvrSession: (payload: StartIvrSessionRequest): Promise<IvrSessionResponse> =>
    request<IvrSessionResponse>("/ivr/sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  sendIvrDtmf: (
    sessionId: string,
    payload: DtmfInputRequest,
  ): Promise<IvrSessionResponse> =>
    request<IvrSessionResponse>(`/ivr/sessions/${sessionId}/dtmf`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMapPoints: (): Promise<MapPointResponse[]> =>
    request<MapPointResponse[]>("/logistics/map-points"),

  getMarketPrices: (): Promise<MarketPriceResponse[]> =>
    request<MarketPriceResponse[]>("/market-prices"),

  syncMarketPrices: (): Promise<{
    synced_count: number;
    provider_configured: boolean;
    message: string;
  }> =>
    request<{ synced_count: number; provider_configured: boolean; message: string }>(
      "/market-prices/sync",
      { method: "POST" },
    ),

  getMyNotifications: (): Promise<NotificationResponse[]> =>
    request<NotificationResponse[]>("/notifications"),

  acknowledgeNotification: (notificationId: string): Promise<NotificationResponse> =>
    request<NotificationResponse>(`/notifications/${notificationId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  acknowledgeAllNotifications: (): Promise<{ acknowledged_count: number }> =>
    request<{ acknowledged_count: number }>("/notifications/acknowledge-all", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  getMyFarmerProfile: (): Promise<FarmerSelfProfileResponse> =>
    request<FarmerSelfProfileResponse>("/farmers/me/profile"),

  updateMyFarmerProfile: (
    payload: FarmerSelfProfileUpdateRequest,
  ): Promise<FarmerSelfProfileResponse> =>
    request<FarmerSelfProfileResponse>("/farmers/me/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getMyBuyerProfile: (): Promise<BuyerSelfProfileResponse> =>
    request<BuyerSelfProfileResponse>("/buyers/me/profile"),

  updateMyBuyerProfile: (
    payload: BuyerSelfProfileUpdateRequest,
  ): Promise<BuyerSelfProfileResponse> =>
    request<BuyerSelfProfileResponse>("/buyers/me/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getAdminOverview: (): Promise<AdminOperationalOverview> =>
    request<AdminOperationalOverview>("/admin/overview"),

  getAdminUsers: (role?: string): Promise<AdminUserSummary[]> =>
    request<AdminUserSummary[]>(role ? `/admin/users?role=${encodeURIComponent(role)}` : "/admin/users"),

  updateAdminUserStatus: (
    userId: string,
    payload: UpdateUserStatusRequest,
  ): Promise<AdminUserSummary> =>
    request<AdminUserSummary>(`/admin/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  verifyBuyer: (buyerId: string, payload: VerifyBuyerRequest): Promise<AdminUserSummary> =>
    request<AdminUserSummary>(`/admin/buyers/${buyerId}/verify`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getOperatorPermissions: (): Promise<OperatorPermissionSummary[]> =>
    request<OperatorPermissionSummary[]>("/admin/operator-permissions"),

  revokeOperatorPermission: (relationshipId: string): Promise<OperatorPermissionSummary> =>
    request<OperatorPermissionSummary>(`/admin/operator-permissions/${relationshipId}/revoke`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  getAdminDisputes: (): Promise<DisputeCaseSummary[]> =>
    request<DisputeCaseSummary[]>("/admin/disputes"),

  resolveAdminDispute: (
    disputeId: string,
    payload: ResolveDisputeRequest,
  ): Promise<DisputeCaseSummary> =>
    request<DisputeCaseSummary>(`/admin/disputes/${disputeId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAdminAuctions: (params?: {
    q?: string;
    crop_code?: string;
    status_filter?: string;
  }): Promise<AdminAuctionSummary[]> => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set("q", params.q);
    if (params?.crop_code) sp.set("crop_code", params.crop_code);
    if (params?.status_filter) sp.set("status_filter", params.status_filter);
    const qs = sp.toString();
    return request<AdminAuctionSummary[]>(`/admin/auctions${qs ? `?${qs}` : ""}`);
  },

  getAdminFailedCollections: (params?: {
    q?: string;
    classification?: string;
  }): Promise<AdminFailedCollectionSummary[]> => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set("q", params.q);
    if (params?.classification) sp.set("classification", params.classification);
    const qs = sp.toString();
    return request<AdminFailedCollectionSummary[]>(
      `/admin/failed-collections${qs ? `?${qs}` : ""}`,
    );
  },

  getAdminRecoveries: (): Promise<AdminRecoverySummary[]> =>
    request<AdminRecoverySummary[]>("/admin/recovery"),

  getAdminAuditEvents: (action?: string, q?: string): Promise<AuditEventSummary[]> => {
    const sp = new URLSearchParams();
    if (action) sp.set("action", action);
    if (q) sp.set("q", q);
    const qs = sp.toString();
    return request<AuditEventSummary[]>(`/admin/audit-events${qs ? `?${qs}` : ""}`);
  },

  getImpactAnalytics: (params: {
    start_date?: string;
    end_date?: string;
    crop_code?: string;
    location?: string;
    include_simulated?: boolean;
  }): Promise<ImpactAnalyticsResponse> => {
    const search = new URLSearchParams();
    if (params.start_date) search.set("start_date", params.start_date);
    if (params.end_date) search.set("end_date", params.end_date);
    if (params.crop_code) search.set("crop_code", params.crop_code);
    if (params.location) search.set("location", params.location);
    if (params.include_simulated) search.set("include_simulated", "true");
    const qs = search.toString();
    return request<ImpactAnalyticsResponse>(`/analytics/impact${qs ? `?${qs}` : ""}`);
  },

  getDemoStatus: (): Promise<{
    demo_mode_enabled: boolean;
    app_env: string;
    demo_auction_duration_seconds: number;
  }> => request("/admin/demo/status"),

  startDemoScenario: (): Promise<{
    listing_id: string;
    auction_id: string;
    quantity_grams: number;
    ends_at: string;
  }> =>
    request("/admin/demo/scenario/start", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  simulateDemoBids: (auctionId: string): Promise<{ auction_id: string; bids_placed: number }> =>
    request("/admin/demo/scenario/simulate-bids", {
      method: "POST",
      body: JSON.stringify({ auction_id: auctionId }),
    }),

  advanceDemoAllocate: (
    auctionId: string,
  ): Promise<{
    auction_id: string;
    allocation_run_id: string;
    solver_status: string;
    orders_created: number;
  }> =>
    request("/admin/demo/scenario/advance-allocate", {
      method: "POST",
      body: JSON.stringify({ auction_id: auctionId }),
    }),

  simulateDemoCancellation: (
    auctionId: string,
  ): Promise<{
    cancelled_order_id: string;
    released_grams: number;
    recovered_orders: number;
  }> =>
    request("/admin/demo/scenario/simulate-cancellation", {
      method: "POST",
      body: JSON.stringify({ auction_id: auctionId }),
    }),

  recordDemoCollection: (
    auctionId: string,
  ): Promise<{ listing_id: string; collected_grams: number }> =>
    request("/admin/demo/scenario/record-collection", {
      method: "POST",
      body: JSON.stringify({ auction_id: auctionId }),
    }),

  resetDemoScenario: (): Promise<{ cleared_simulated_listings: number }> =>
    request("/admin/demo/scenario/reset", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  getMyOrders: (): Promise<OrderSummaryResponse[]> =>
    request<OrderSummaryResponse[]>("/orders/mine"),

  confirmOrder: (orderId: string): Promise<OrderSummaryResponse> =>
    request<OrderSummaryResponse>(`/orders/${orderId}/confirm`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  cancelOrder: (orderId: string, payload: CancelOrderRequest): Promise<CancelOrderResponse> =>
    request<CancelOrderResponse>(`/orders/${orderId}/cancel`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  collectOrder: (orderId: string, payload: CollectOrderRequest): Promise<OrderSummaryResponse> =>
    request<OrderSummaryResponse>(`/orders/${orderId}/collect`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  acknowledgeOrderPayment: (
    orderId: string,
    payload: PaymentAckRequest,
  ): Promise<OrderSummaryResponse> =>
    request<OrderSummaryResponse>(`/orders/${orderId}/payment-ack`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  disputeOrder: (orderId: string, payload: DisputeOrderRequest): Promise<unknown> =>
    request(`/orders/${orderId}/dispute`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMyReliability: (): Promise<BuyerReliabilitySummaryResponse> =>
    request<BuyerReliabilitySummaryResponse>("/orders/reliability/me"),

  uploadProducePhoto: async (
    file: Blob,
    filename: string,
    farmerId?: string,
  ): Promise<{ object_key: string; url: string; content_type: string; size_bytes: number }> => {
    const form = new FormData();
    form.append("file", file, filename);
    const headers: Record<string, string> = {};
    if (inMemoryAccessToken) {
      headers.Authorization = `Bearer ${inMemoryAccessToken}`;
    }
    const qs = farmerId ? `?farmer_id=${encodeURIComponent(farmerId)}` : "";
    const resp = await fetch(`${API_V1_BASE}/listings/photos${qs}`, {
      method: "POST",
      credentials: "include",
      headers,
      body: form,
    });
    if (!resp.ok) {
      throw new ApiError(resp.status, "photo_upload_failed", "Failed to upload produce photo");
    }
    return (await resp.json()) as {
      object_key: string;
      url: string;
      content_type: string;
      size_bytes: number;
    };
  },

  deleteProducePhoto: (objectKey: string): Promise<{ deleted: boolean }> =>
    request<{ deleted: boolean }>(`/listings/photos/${objectKey}`, {
      method: "DELETE",
    }),
};
