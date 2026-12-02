import { Gavel, Package, Sprout } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, Route, Routes } from "react-router-dom";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { DataTable } from "@/components/common/DataTable";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { ProduceCard } from "@/components/common/ProduceCard";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { VoicePrompt } from "@/components/common/VoicePrompt";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ProduceRegistrationForm } from "@/features/listings/ProduceRegistrationForm";
import { PrintableReceiptCard } from "@/features/listings/PrintableReceiptCard";
import { MarketReferencePricesView } from "@/features/market/MarketReferencePricesView";
import { getLocalizedCropName } from "@/lib/crop";
import { formatIstDateTime } from "@/lib/format";
import {
  useCancelUncommittedMutation,
  useMyListingsQuery,
} from "@/hooks/queries";
import { OrdersPanel } from "@/features/orders/OrdersPanel";
import { FarmerProfileView } from "@/features/profiles/ProfilePages";
import type { FarmerListingDetailResponse } from "@/services/api";
import {
  AllocationProposalPanel,
  ReadOnlyAuctionModal,
  ReservePriceModal,
} from "./ListingManagementControls";

function FarmerSummaryStats({
  listingsCount,
  totalAvailableGrams,
  totalEstimatedFloorPaise,
}: {
  listingsCount: number;
  totalAvailableGrams: number;
  totalEstimatedFloorPaise: number;
}) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <StatCard
        label={t("nav.farmer.auctions")}
        value={listingsCount}
        icon={<Sprout className="h-5 w-5" />}
      />
      <StatCard
        label={t("listing.availableQty")}
        value={<QuantityDisplay grams={totalAvailableGrams} />}
        icon={<Package className="h-5 w-5" />}
      />
      <StatCard
        label={t("farmerForm.estimatedNetRevenue")}
        value={<CurrencyDisplay paise={totalEstimatedFloorPaise} />}
        icon={<Gavel className="h-5 w-5" />}
      />
    </div>
  );
}

function FarmerSellHome() {
  const { t } = useTranslation();
  const myListingsQuery = useMyListingsQuery();

  const listings = myListingsQuery.data ?? [];
  const activeListings = listings.filter(
    (item) =>
      item.status !== "EXPIRED" &&
      item.status !== "CANCELLED" &&
      !(
        item.status === "ACTIVE" &&
        item.reserved_quantity_grams === 0 &&
        item.collected_quantity_grams === 0 &&
        new Date(item.spoilage_deadline_at).getTime() <= Date.now()
      ),
  );
  const totalAvailableGrams = activeListings.reduce(
    (sum, item) => sum + item.available_quantity_grams,
    0,
  );
  const totalEstimatedFloorPaise = activeListings.reduce(
    (sum, item) =>
      sum + Math.round((item.available_quantity_grams / 1000) * item.floor_price_paise_per_kg),
    0,
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.farmer.sell")}
        description={t("tagline")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/farmer/auctions"
              className="inline-flex min-h-10 items-center rounded-lg border border-brand-border bg-white px-3 py-2 text-sm font-semibold text-brand-primary hover:bg-brand-muted"
            >
              {t("nav.farmer.auctions")} ({listings.length})
            </Link>
            <VoicePrompt text={`${t("nav.farmer.sell")}. ${t("tagline")}`} />
          </div>
        }
      />

      <FarmerSummaryStats
        listingsCount={listings.length}
        totalAvailableGrams={totalAvailableGrams}
        totalEstimatedFloorPaise={totalEstimatedFloorPaise}
      />

      <ProduceRegistrationForm />
    </div>
  );
}

function FarmerAuctionsView() {
  const { t, i18n } = useTranslation();
  const myListingsQuery = useMyListingsQuery();
  const cancelMutation = useCancelUncommittedMutation();
  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
  const [editPriceListing, setEditPriceListing] =
    useState<FarmerListingDetailResponse | null>(null);
  const [viewAuctionId, setViewAuctionId] = useState<string | null>(null);

  const listings = myListingsQuery.data ?? [];
  const activeListings = listings.filter(
    (item) =>
      item.status !== "EXPIRED" &&
      item.status !== "CANCELLED" &&
      !(
        item.status === "ACTIVE" &&
        item.reserved_quantity_grams === 0 &&
        item.collected_quantity_grams === 0 &&
        new Date(item.spoilage_deadline_at).getTime() <= Date.now()
      ),
  );
  const totalAvailableGrams = activeListings.reduce(
    (sum, item) => sum + item.available_quantity_grams,
    0,
  );
  const totalEstimatedFloorPaise = activeListings.reduce(
    (sum, item) =>
      sum + Math.round((item.available_quantity_grams / 1000) * item.floor_price_paise_per_kg),
    0,
  );

  const handleConfirmCancel = async () => {
    if (!cancelTargetId) return;
    await cancelMutation.mutateAsync(cancelTargetId);
    setCancelTargetId(null);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.farmer.auctions")}
        description={t("tagline")}
        actions={
          <Link
            to="/farmer"
            className="inline-flex min-h-10 items-center rounded-lg bg-brand-primary px-4 py-2 text-sm font-semibold text-white hover:bg-brand-primary-hover"
          >
            {t("nav.farmer.sell")}
          </Link>
        }
      />

      <FarmerSummaryStats
        listingsCount={listings.length}
        totalAvailableGrams={totalAvailableGrams}
        totalEstimatedFloorPaise={totalEstimatedFloorPaise}
      />

      <section aria-labelledby="my-listings-heading" className="space-y-6">
        {myListingsQuery.isPending ? (
          <LoadingSkeleton rows={2} />
        ) : myListingsQuery.isError ? (
          <ErrorState
            message={myListingsQuery.error.message}
            onRetry={() => void myListingsQuery.refetch()}
          />
        ) : listings.length === 0 ? (
          <EmptyState title={t("landing.liveListingsEmpty")} />
        ) : (
          (() => {
            const getEffectiveStatus = (item: FarmerListingDetailResponse) =>
              item.status === "EXPIRED" ||
              (item.status === "ACTIVE" &&
                item.reserved_quantity_grams === 0 &&
                item.collected_quantity_grams === 0 &&
                new Date(item.spoilage_deadline_at).getTime() <= Date.now())
                ? "EXPIRED"
                : item.status;

            const isOpenForBuyers = (item: FarmerListingDetailResponse) => {
              const eff = getEffectiveStatus(item);
              if (eff === "EXPIRED" || eff === "CANCELLED" || eff === "COMPLETED") {
                return false;
              }
              const auctionOpen =
                item.auction_status === "OPEN" || item.auction_status === "CLOSING";
              const notPastHardClose =
                !item.bidding_hard_close_at ||
                new Date(item.bidding_hard_close_at).getTime() > Date.now();
              return auctionOpen && notPastHardClose;
            };

            const openAuctionItems = listings.filter(isOpenForBuyers);
            const closedPendingItems = listings.filter((item) => {
              const eff = getEffectiveStatus(item);
              return (
                eff !== "EXPIRED" &&
                eff !== "CANCELLED" &&
                eff !== "COMPLETED" &&
                !isOpenForBuyers(item)
              );
            });
            const pastItems = listings.filter((item) => {
              const eff = getEffectiveStatus(item);
              return eff === "EXPIRED" || eff === "CANCELLED" || eff === "COMPLETED";
            });

            const renderListingCard = (item: FarmerListingDetailResponse) => {
              const effectiveStatus = getEffectiveStatus(item);
              const badgeStatus =
                !isOpenForBuyers(item) && effectiveStatus === "ACTIVE" && item.auction_status
                  ? item.auction_status
                  : effectiveStatus;
              return (
                <ProduceCard
                  key={item.id}
                  title={getLocalizedCropName(item, i18n.language)}
                  status={badgeStatus}
                  availableGrams={item.available_quantity_grams}
                  floorPricePaisePerKg={item.floor_price_paise_per_kg}
                  approxLocation={item.approx_location_label}
                  spoilageDeadlineUtc={
                    isOpenForBuyers(item) && item.bidding_hard_close_at
                      ? item.bidding_hard_close_at
                      : item.spoilage_deadline_at
                  }
                  isSimulated={item.is_simulated}
                  actions={
                    <div className="space-y-2">
                      <div className="flex flex-wrap gap-2">
                        {effectiveStatus === "ACTIVE" &&
                        item.reserved_quantity_grams === 0 &&
                        item.collected_quantity_grams === 0 ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setEditPriceListing(item)}
                          >
                            {t("farmer.editReservePriceBtn", "Edit Reserve Price")}
                          </Button>
                        ) : null}
                        {item.auction_id ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setViewAuctionId(item.auction_id ?? null)}
                          >
                            {t("farmer.viewLiveBidsBtn", "Live Bid")}
                          </Button>
                        ) : null}
                        {item.available_quantity_grams > 0 ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setCancelTargetId(item.id)}
                          >
                            {t("farmerForm.cancelUncommitted")}
                          </Button>
                        ) : null}
                      </div>
                      <PrintableReceiptCard listingId={item.id} />
                    </div>
                  }
                />
              );
            };

            return (
              <div className="space-y-8">
                <div className="space-y-3">
                  <h2 id="my-listings-heading" className="text-xl font-bold text-brand-ink">
                    {t("farmer.activeAuctionsHeading", "Active Auctions")} ({openAuctionItems.length})
                  </h2>
                  {openAuctionItems.length === 0 ? (
                    <EmptyState title={t("landing.liveListingsEmpty")} />
                  ) : (
                    <div className="grid gap-4 sm:grid-cols-2">
                      {openAuctionItems.map(renderListingCard)}
                    </div>
                  )}
                </div>

                {closedPendingItems.length > 0 ? (
                  <div className="space-y-3">
                    <h2 className="text-xl font-bold text-brand-ink">
                      {t("farmer.closedPendingHeading", "Bidding Closed / Pending Allocation")} (
                      {closedPendingItems.length})
                    </h2>
                    <div className="grid gap-4 sm:grid-cols-2">
                      {closedPendingItems.map(renderListingCard)}
                    </div>
                  </div>
                ) : null}

                {pastItems.length > 0 ? (
                  <div className="space-y-3">
                    <h2 className="text-xl font-bold text-brand-ink">
                      {t("farmer.pastAuctionsHeading", "Completed & Past Auctions")} (
                      {pastItems.length})
                    </h2>
                    <Card className="p-0 overflow-hidden">
                      <DataTable<FarmerListingDetailResponse>
                        columns={[
                          {
                            key: "crop",
                            header: t("admin.colCrop", "Crop"),
                            render: (row) => getLocalizedCropName(row, i18n.language),
                          },
                          {
                            key: "status",
                            header: t("admin.colStatus", "Status"),
                            render: (row) => (
                              <StatusBadge status={getEffectiveStatus(row)} />
                            ),
                          },
                          {
                            key: "qty",
                            header: t("admin.colQuantity", "Quantity"),
                            render: (row) => (
                              <QuantityDisplay grams={row.total_quantity_grams} />
                            ),
                          },
                          {
                            key: "price",
                            header: t("admin.colReserve", "Reserve"),
                            render: (row) => (
                              <CurrencyDisplay
                                paise={row.floor_price_paise_per_kg}
                                suffix="/ kg"
                              />
                            ),
                          },
                          {
                            key: "deadline",
                            header: t("admin.colDeadline", "Deadline (IST)"),
                            render: (row) =>
                              formatIstDateTime(row.spoilage_deadline_at, i18n.language),
                          },
                        ]}
                        rows={pastItems}
                        getRowKey={(row) => row.id}
                        emptyTitle={t("common.noRecords")}
                      />
                    </Card>
                  </div>
                ) : null}
              </div>
            );
          })()
        )}
      </section>

      <ConfirmDialog
        open={cancelTargetId !== null}
        title={t("farmerForm.cancelUncommitted")}
        description={t("farmerForm.cancelUncommittedConfirm")}
        destructive
        onConfirm={() => void handleConfirmCancel()}
        onCancel={() => setCancelTargetId(null)}
      />

      <ReservePriceModal
        key={editPriceListing?.id ?? "none"}
        listing={editPriceListing}
        onClose={() => setEditPriceListing(null)}
      />

      <ReadOnlyAuctionModal
        auctionId={viewAuctionId}
        onClose={() => setViewAuctionId(null)}
      />
    </div>
  );
}

function FarmerOffersView() {
  const { t, i18n } = useTranslation();
  const listingsQuery = useMyListingsQuery();
  const listings = (listingsQuery.data ?? []).filter(
    (l) =>
      Boolean(l.auction_id) &&
      l.status !== "EXPIRED" &&
      l.status !== "CANCELLED" &&
      !(
        l.status === "ACTIVE" &&
        l.reserved_quantity_grams === 0 &&
        l.collected_quantity_grams === 0 &&
        new Date(l.spoilage_deadline_at).getTime() <= Date.now()
      ),
  );
  const [viewAuctionId, setViewAuctionId] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.farmer.offers")} />
      {listingsQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : listings.length === 0 ? (
        <EmptyState
          title={t("common.noRecords")}
          description={t("farmer.noActiveOffers", "No active auction offers to review yet.")}
        />
      ) : (
        <div className="space-y-4">
          {listings.map((listing) => (
            <Card key={listing.id} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-brand-ink">
                <span>
                  {getLocalizedCropName(listing, i18n.language)} •{" "}
                  <QuantityDisplay grams={listing.total_quantity_grams} /> •{" "}
                  <CurrencyDisplay paise={listing.floor_price_paise_per_kg} />/kg
                </span>
                {listing.auction_id ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setViewAuctionId(listing.auction_id ?? null)}
                  >
                    {t("farmer.viewLiveBidsBtn", "Live Bid")}
                  </Button>
                ) : null}
              </div>
              {listing.auction_id && (
                <AllocationProposalPanel auctionId={listing.auction_id} />
              )}
            </Card>
          ))}
        </div>
      )}
      <ReadOnlyAuctionModal
        auctionId={viewAuctionId}
        onClose={() => setViewAuctionId(null)}
      />
    </div>
  );
}

function FarmerOrdersView() {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.farmer.orders")} />
      <OrdersPanel role="FARMER" />
    </div>
  );
}

export function FarmerDashboard() {
  return (
    <Routes>
      <Route index element={<FarmerSellHome />} />
      <Route path="auctions" element={<FarmerAuctionsView />} />
      <Route path="offers" element={<FarmerOffersView />} />
      <Route path="orders" element={<FarmerOrdersView />} />
      <Route path="prices" element={<MarketReferencePricesView />} />
      <Route path="profile" element={<FarmerProfileView />} />
    </Routes>
  );
}
