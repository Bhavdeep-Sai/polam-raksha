import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  apiClient,
  type AssistedFarmerOnboardRequest,
  type AuctionFilterParams,
  type BuyerSelfProfileUpdateRequest,
  type CancelOrderRequest,
  type CollectOrderRequest,
  type CreateCropRequest,
  type CreateListingRequest,
  type DisputeOrderRequest,
  type FarmerSelfProfileUpdateRequest,
  type PaymentAckRequest,
  type PlaceBidRequest,
  type RegisterRequest,
  type ResolveDisputeRequest,
  type RunAllocationRequest,
  type SchedulePreviewRequest,
  type UpdateCropRequest,
  type UpdateListingRequest,
  type UpdateUserStatusRequest,
  type VerifyBuyerRequest,
} from "@/services/api";

export const queryKeys = {
  system: {
    health: ["system", "health"] as const,
    ready: ["system", "ready"] as const,
  },
  crops: {
    all: ["crops", "all"] as const,
    adminAll: ["crops", "adminAll"] as const,
  },
  listings: {
    public: ["listings", "public"] as const,
    mine: (farmerId?: string) => ["listings", "mine", farmerId ?? "self"] as const,
  },
  auctions: {
    open: ["auctions", "open"] as const,
    openFiltered: (filters?: AuctionFilterParams) =>
      ["auctions", "open", filters ?? {}] as const,
    myBids: ["auctions", "myBids"] as const,
    detail: (auctionId: string) => ["auctions", "detail", auctionId] as const,
  },
  allocations: {
    byAuction: (auctionId: string) => ["allocations", "auction", auctionId] as const,
    adminAll: ["allocations", "admin"] as const,
  },
  logistics: {
    mapPoints: ["logistics", "mapPoints"] as const,
  },
  marketPrices: {
    all: ["marketPrices", "all"] as const,
  },
  notifications: {
    mine: ["notifications", "mine"] as const,
  },
  admin: {
    overview: ["admin", "overview"] as const,
    users: (role?: string) => ["admin", "users", role ?? "all"] as const,
    auctions: (params?: Record<string, unknown>) =>
      ["admin", "auctions", params ?? {}] as const,
    failedCollections: (params?: Record<string, unknown>) =>
      ["admin", "failedCollections", params ?? {}] as const,
    recoveries: ["admin", "recoveries"] as const,
    permissions: ["admin", "permissions"] as const,
    disputes: ["admin", "disputes"] as const,
    audit: (action?: string, q?: string) =>
      ["admin", "audit", action ?? "all", q ?? ""] as const,
  },
  analytics: {
    impact: (params: Record<string, unknown>) => ["analytics", "impact", params] as const,
  },
  farmers: {
    profile: (farmerId: string) => ["farmers", "profile", farmerId] as const,
    meProfile: ["farmers", "me", "profile"] as const,
    assisted: ["farmers", "assisted"] as const,
  },
  buyers: {
    meProfile: ["buyers", "me", "profile"] as const,
  },
  orders: {
    mine: ["orders", "mine"] as const,
    reliability: ["orders", "reliability", "me"] as const,
  },
};

export function useHealthQuery() {
  return useQuery({
    queryKey: queryKeys.system.health,
    queryFn: apiClient.getHealth,
  });
}

export function useReadinessQuery() {
  return useQuery({
    queryKey: queryKeys.system.ready,
    queryFn: apiClient.getReadiness,
  });
}

export function useCropsQuery() {
  return useQuery({
    queryKey: queryKeys.crops.all,
    queryFn: () => apiClient.getCrops(false),
  });
}

export function useAdminCropsQuery() {
  return useQuery({
    queryKey: queryKeys.crops.adminAll,
    queryFn: () => apiClient.getCrops(true),
  });
}

export function useCreateCropMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateCropRequest) => apiClient.createCrop(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.crops.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.crops.adminAll });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function useUpdateCropMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ cropId, payload }: { cropId: string; payload: UpdateCropRequest }) =>
      apiClient.updateCrop(cropId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.crops.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.crops.adminAll });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function usePublicListingsQuery() {
  return useQuery({
    queryKey: queryKeys.listings.public,
    queryFn: apiClient.getPublicListings,
  });
}

export function useMyListingsQuery(farmerId?: string) {
  return useQuery({
    queryKey: queryKeys.listings.mine(farmerId),
    queryFn: () => apiClient.getMyListings(farmerId),
  });
}

export function useAssistedOverviewQuery() {
  return useQuery({
    queryKey: queryKeys.farmers.assisted,
    queryFn: apiClient.getAssistedOverview,
  });
}

export function useRegisterMutation() {
  return useMutation({
    mutationFn: (payload: RegisterRequest) => apiClient.register(payload),
  });
}

export function useSchedulePreviewMutation() {
  return useMutation({
    mutationFn: (payload: SchedulePreviewRequest) =>
      apiClient.previewListingSchedule(payload),
  });
}

export function useCreateListingMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateListingRequest) => apiClient.createListing(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.listings.public });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.farmers.assisted });
    },
  });
}

export function useUpdateListingMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      listingId,
      payload,
    }: {
      listingId: string;
      payload: UpdateListingRequest;
    }) => apiClient.updateListing(listingId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.listings.public });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auctions.open });
      void queryClient.invalidateQueries({ queryKey: ["auctions", "detail"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auctions.myBids });
    },
  });
}

export function useCancelUncommittedMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (listingId: string) => apiClient.cancelUncommittedListing(listingId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.listings.public });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
    },
  });
}

export function useAssistedOnboardMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AssistedFarmerOnboardRequest) =>
      apiClient.onboardFarmerAssisted(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.farmers.assisted });
    },
  });
}

export function useOpenAuctionsQuery(filters?: AuctionFilterParams) {
  return useQuery({
    queryKey: queryKeys.auctions.openFiltered(filters),
    queryFn: () => apiClient.getOpenAuctions(filters),
  });
}

export function useMyBidsQuery() {
  return useQuery({
    queryKey: queryKeys.auctions.myBids,
    queryFn: apiClient.getMyBids,
  });
}

export function useAuctionDetailQuery(auctionId: string) {
  return useQuery({
    queryKey: queryKeys.auctions.detail(auctionId),
    queryFn: () => apiClient.getAuctionDetail(auctionId),
    enabled: Boolean(auctionId),
  });
}

export function usePlaceBidMutation(auctionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PlaceBidRequest) => apiClient.placeBid(auctionId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.auctions.detail(auctionId), updated);
      void queryClient.invalidateQueries({ queryKey: queryKeys.auctions.open });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auctions.myBids });
    },
  });
}

export function useAuctionAllocationsQuery(auctionId: string | null) {
  return useQuery({
    queryKey: queryKeys.allocations.byAuction(auctionId ?? ""),
    queryFn: () => apiClient.getAuctionAllocations(auctionId ?? ""),
    enabled: Boolean(auctionId),
  });
}

export function useAdminAllocationRunsQuery() {
  return useQuery({
    queryKey: queryKeys.allocations.adminAll,
    queryFn: apiClient.getAdminAllocationRuns,
  });
}

export function useRunAllocationMutation(auctionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: RunAllocationRequest) =>
      apiClient.runAllocation(auctionId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.allocations.byAuction(auctionId),
      });
    },
  });
}

export function useApproveAllocationMutation(auctionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: string | { runId: string; consentConfirmed?: boolean }) =>
      typeof input === "string"
        ? apiClient.approveAllocation(input)
        : apiClient.approveAllocation(input.runId, {
            consent_confirmed: input.consentConfirmed,
          }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.allocations.byAuction(auctionId),
      });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
      void queryClient.invalidateQueries({ queryKey: queryKeys.farmers.assisted });
    },
  });
}

export function useRejectAllocationMutation(auctionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      runId,
      reason,
      consentConfirmed,
    }: {
      runId: string;
      reason?: string;
      consentConfirmed?: boolean;
    }) =>
      apiClient.rejectAllocation(runId, {
        reason,
        consent_confirmed: consentConfirmed,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.allocations.byAuction(auctionId),
      });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auctions.myBids });
      void queryClient.invalidateQueries({ queryKey: queryKeys.farmers.assisted });
    },
  });
}

export function useMapPointsQuery() {
  return useQuery({
    queryKey: queryKeys.logistics.mapPoints,
    queryFn: apiClient.getMapPoints,
  });
}

export function useMarketPricesQuery() {
  return useQuery({
    queryKey: queryKeys.marketPrices.all,
    queryFn: apiClient.getMarketPrices,
  });
}

export function useMyNotificationsQuery() {
  return useQuery({
    queryKey: queryKeys.notifications.mine,
    queryFn: apiClient.getMyNotifications,
    refetchInterval: 15_000,
  });
}

export function useAcknowledgeNotificationMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiClient.acknowledgeNotification(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.notifications.mine });
    },
  });
}

export function useAcknowledgeAllNotificationsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: apiClient.acknowledgeAllNotifications,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.notifications.mine });
    },
  });
}

export function useMyFarmerProfileQuery() {
  return useQuery({
    queryKey: queryKeys.farmers.meProfile,
    queryFn: apiClient.getMyFarmerProfile,
  });
}

export function useUpdateMyFarmerProfileMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: FarmerSelfProfileUpdateRequest) =>
      apiClient.updateMyFarmerProfile(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.farmers.meProfile });
    },
  });
}

export function useMyBuyerProfileQuery() {
  return useQuery({
    queryKey: queryKeys.buyers.meProfile,
    queryFn: apiClient.getMyBuyerProfile,
  });
}

export function useUpdateMyBuyerProfileMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: BuyerSelfProfileUpdateRequest) =>
      apiClient.updateMyBuyerProfile(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.buyers.meProfile });
    },
  });
}

export function useAdminOverviewQuery() {
  return useQuery({
    queryKey: queryKeys.admin.overview,
    queryFn: apiClient.getAdminOverview,
  });
}

export function useAdminUsersQuery(role?: string) {
  return useQuery({
    queryKey: queryKeys.admin.users(role),
    queryFn: () => apiClient.getAdminUsers(role),
  });
}

export function useUpdateAdminUserStatusMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, payload }: { userId: string; payload: UpdateUserStatusRequest }) =>
      apiClient.updateAdminUserStatus(userId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function useVerifyBuyerMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ buyerId, payload }: { buyerId: string; payload: VerifyBuyerRequest }) =>
      apiClient.verifyBuyer(buyerId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function useOperatorPermissionsQuery() {
  return useQuery({
    queryKey: queryKeys.admin.permissions,
    queryFn: apiClient.getOperatorPermissions,
  });
}

export function useRevokeOperatorPermissionMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (relationshipId: string) => apiClient.revokeOperatorPermission(relationshipId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.permissions });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function useAdminDisputesQuery() {
  return useQuery({
    queryKey: queryKeys.admin.disputes,
    queryFn: apiClient.getAdminDisputes,
  });
}

export function useResolveDisputeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ disputeId, payload }: { disputeId: string; payload: ResolveDisputeRequest }) =>
      apiClient.resolveAdminDispute(disputeId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.disputes });
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.overview });
      void queryClient.invalidateQueries({ queryKey: ["admin", "audit"] });
    },
  });
}

export function useAdminAuctionsQuery(params?: {
  q?: string;
  crop_code?: string;
  status_filter?: string;
}) {
  return useQuery({
    queryKey: queryKeys.admin.auctions(params),
    queryFn: () => apiClient.getAdminAuctions(params),
  });
}

export function useAdminFailedCollectionsQuery(params?: {
  q?: string;
  classification?: string;
}) {
  return useQuery({
    queryKey: queryKeys.admin.failedCollections(params),
    queryFn: () => apiClient.getAdminFailedCollections(params),
  });
}

export function useAdminRecoveriesQuery() {
  return useQuery({
    queryKey: queryKeys.admin.recoveries,
    queryFn: apiClient.getAdminRecoveries,
  });
}

export function useAdminAuditEventsQuery(action?: string, q?: string) {
  return useQuery({
    queryKey: queryKeys.admin.audit(action, q),
    queryFn: () => apiClient.getAdminAuditEvents(action, q),
  });
}

export function useImpactAnalyticsQuery(params: {
  start_date?: string;
  end_date?: string;
  crop_code?: string;
  location?: string;
  include_simulated?: boolean;
}) {
  return useQuery({
    queryKey: queryKeys.analytics.impact(params),
    queryFn: () => apiClient.getImpactAnalytics(params),
  });
}

export function useMyOrdersQuery() {
  return useQuery({
    queryKey: queryKeys.orders.mine,
    queryFn: apiClient.getMyOrders,
  });
}

export function useMyReliabilityQuery() {
  return useQuery({
    queryKey: queryKeys.orders.reliability,
    queryFn: apiClient.getMyReliability,
  });
}

export function useConfirmOrderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (orderId: string) => apiClient.confirmOrder(orderId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
    },
  });
}

export function useCancelOrderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, payload }: { orderId: string; payload: CancelOrderRequest }) =>
      apiClient.cancelOrder(orderId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.reliability });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
    },
  });
}

export function useCollectOrderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, payload }: { orderId: string; payload: CollectOrderRequest }) =>
      apiClient.collectOrder(orderId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
      void queryClient.invalidateQueries({ queryKey: ["listings", "mine"] });
    },
  });
}

export function usePaymentAckMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, payload }: { orderId: string; payload: PaymentAckRequest }) =>
      apiClient.acknowledgeOrderPayment(orderId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
    },
  });
}

export function useDisputeOrderMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, payload }: { orderId: string; payload: DisputeOrderRequest }) =>
      apiClient.disputeOrder(orderId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.orders.mine });
    },
  });
}
