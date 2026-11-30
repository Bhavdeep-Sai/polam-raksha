import { Gavel, Shield, TrendingUp } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Route, Routes, useNavigate, useSearchParams } from "react-router-dom";

import { AuctionStatus } from "@/components/common/AuctionStatus";
import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { LiveAuctionView } from "@/features/auctions/LiveAuctionView";
import { ProduceMap } from "@/features/logistics/ProduceMap";
import { OrdersPanel } from "@/features/orders/OrdersPanel";
import { BuyerProfileView } from "@/features/profiles/ProfilePages";
import { Input } from "@/components/ui/input";
import {
  useCropsQuery,
  useMyBidsQuery,
  useMyReliabilityQuery,
  useOpenAuctionsQuery,
} from "@/hooks/queries";
import { getLocalizedCropName } from "@/lib/crop";
import { formatIstDateTime } from "@/lib/format";
import type { AuctionFilterParams } from "@/services/api";

function useBuyerAuctionCatalog() {
  const [searchParams, setSearchParams] = useSearchParams();
  const cropsQuery = useCropsQuery();

  const cropCode = searchParams.get("crop") ?? "";
  const searchQuery = searchParams.get("q") ?? "";
  const maxPriceRupees = searchParams.get("maxPrice") ?? "";
  const minQtyKg = searchParams.get("minQty") ?? "";
  const statusFilter = searchParams.get("status") ?? "";
  const selectedAuctionId = searchParams.get("auctionId");

  const updateParam = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value.trim()) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    setSearchParams(next, { replace: true });
  };

  const resetFilters = () => {
    const next = new URLSearchParams();
    if (selectedAuctionId) next.set("auctionId", selectedAuctionId);
    setSearchParams(next, { replace: true });
  };

  const backendFilters: AuctionFilterParams = useMemo(() => {
    const f: AuctionFilterParams = {};
    if (cropCode) f.crop_code = cropCode;
    if (searchQuery.trim()) f.q = searchQuery.trim();
    const parsedPrice = Number(maxPriceRupees);
    if (maxPriceRupees && Number.isFinite(parsedPrice) && parsedPrice > 0) {
      f.max_price_paise = Math.round(parsedPrice * 100);
    }
    const parsedQty = Number(minQtyKg);
    if (minQtyKg && Number.isFinite(parsedQty) && parsedQty > 0) {
      f.min_qty_grams = Math.round(parsedQty * 1000);
    }
    if (statusFilter) f.status_filter = statusFilter;
    return f;
  }, [cropCode, searchQuery, maxPriceRupees, minQtyKg, statusFilter]);

  const hasActiveFilters = Boolean(
    cropCode || searchQuery.trim() || maxPriceRupees || minQtyKg || statusFilter,
  );

  const auctionsQuery = useOpenAuctionsQuery(
    hasActiveFilters ? backendFilters : undefined,
  );
  const auctions = useMemo(() => {
    const raw = auctionsQuery.data ?? [];
    if (statusFilter === "CLOSED") return raw;
    const now = Date.now();
    return raw.filter((a) => new Date(a.ends_at).getTime() > now);
  }, [auctionsQuery.data, statusFilter]);

  const filteredListingIds = useMemo(
    () => new Set(auctions.map((a) => a.listing_id)),
    [auctions],
  );

  return {
    auctions,
    auctionsQuery,
    cropsQuery,
    cropCode,
    searchQuery,
    maxPriceRupees,
    minQtyKg,
    statusFilter,
    selectedAuctionId,
    hasActiveFilters,
    filteredListingIds,
    updateParam,
    resetFilters,
  };
}

function AuctionFilterCard({
  catalog,
  includeStatus = false,
}: {
  catalog: ReturnType<typeof useBuyerAuctionCatalog>;
  includeStatus?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const {
    auctions,
    cropsQuery,
    cropCode,
    searchQuery,
    maxPriceRupees,
    minQtyKg,
    statusFilter,
    hasActiveFilters,
    updateParam,
    resetFilters,
  } = catalog;

  return (
    <Card className="space-y-2.5 p-3 sm:space-y-3 sm:p-5">
      <div
        className={`grid grid-cols-2 gap-2 sm:gap-3 ${includeStatus ? "lg:grid-cols-5" : "lg:grid-cols-4"}`}
      >
        <select
          aria-label={t("buyer.filterCropLabel", "Crop")}
          className="h-10 rounded-lg border border-brand-border bg-white px-3 text-sm text-brand-ink"
          value={cropCode}
          onChange={(e) => updateParam("crop", e.target.value)}
        >
          <option value="">{t("buyer.allCrops", "All Crops")}</option>
          {(cropsQuery.data ?? []).map((c) => (
            <option key={c.id} value={c.code}>
              {i18n.language.startsWith("te") && c.name_te
                ? c.name_te
                : i18n.language.startsWith("hi") && c.name_hi
                  ? c.name_hi
                  : i18n.language.startsWith("ta") && c.name_ta
                    ? c.name_ta
                    : c.name_en}
            </option>
          ))}
        </select>

        <Input
          aria-label={t("buyer.searchCropOrLocation", "Search by crop or location...")}
          placeholder={t("buyer.searchCropOrLocation", "Search by crop or location...")}
          value={searchQuery}
          onChange={(e) => updateParam("q", e.target.value)}
        />

        <Input
          type="number"
          min="1"
          step="1"
          aria-label={t("buyer.maxReservePriceLabel", "Max reserve ₹/kg")}
          placeholder={t("buyer.maxReservePriceLabel", "Max reserve ₹/kg")}
          value={maxPriceRupees}
          onChange={(e) => updateParam("maxPrice", e.target.value)}
        />

        <Input
          type="number"
          min="1"
          step="1"
          aria-label={t("buyer.minAvailableQtyLabel", "Min qty (kg)")}
          placeholder={t("buyer.minAvailableQtyLabel", "Min qty (kg)")}
          value={minQtyKg}
          onChange={(e) => updateParam("minQty", e.target.value)}
        />

        {includeStatus ? (
          <select
            aria-label={t("buyer.filterStatusLabel", "Auction Status")}
            className="h-10 rounded-lg border border-brand-border bg-white px-3 text-sm text-brand-ink"
            value={statusFilter}
            onChange={(e) => updateParam("status", e.target.value)}
          >
            <option value="">{t("buyer.allStatuses", "All Active Statuses")}</option>
            <option value="OPEN">OPEN</option>
            <option value="CLOSING">CLOSING</option>
          </select>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-brand-ink-muted">
        <span>
          {t("buyer.matchingAuctionsCount", {
            count: auctions.length,
            defaultValue: `${auctions.length} matching auctions`,
          })}
        </span>
        {hasActiveFilters ? (
          <Button type="button" variant="outline" size="sm" onClick={resetFilters}>
            {t("buyer.resetFiltersBtn", "Reset Filters")}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}

function BuyerNearbyProduceView() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const reliabilityQuery = useMyReliabilityQuery();
  const catalog = useBuyerAuctionCatalog();
  const { auctions, auctionsQuery, filteredListingIds } = catalog;

  const totalAvailableGrams = useMemo(
    () => auctions.reduce((sum, a) => sum + a.available_quantity_grams, 0),
    [auctions],
  );

  const reliabilityDisplay = reliabilityQuery.data
    ? reliabilityQuery.data.has_sufficient_history
      ? `${reliabilityQuery.data.reliability_score} / 100`
      : t("orders.insufficientHistory", "New (insufficient history)")
    : "...";

  return (
    <div className="space-y-4 sm:space-y-6">
      <PageHeader
        title={t("nav.buyer.discover")}
        description={t(
          "buyer.nearbyProduceSubtitle",
          "Explore nearby available farm produce on the map and filter by crop, location, price, or quantity.",
        )}
      />

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-4">
        <StatCard
          label={t("buyer.nearbyLotsLabel", "Nearby Lots")}
          value={auctions.length}
          icon={<Gavel className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
        <StatCard
          label={t("listing.availableQty")}
          value={<QuantityDisplay grams={totalAvailableGrams} />}
          icon={<TrendingUp className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
        <StatCard
          className="col-span-2 sm:col-span-1"
          label={t("nav.buyer.reliability")}
          value={reliabilityDisplay}
          icon={<Shield className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
      </div>

      <AuctionFilterCard catalog={catalog} />

      <ProduceMap allowedListingIds={filteredListingIds} />

      {auctionsQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : auctionsQuery.isError ? (
        <ErrorState
          message={auctionsQuery.error.message}
          onRetry={() => void auctionsQuery.refetch()}
        />
      ) : auctions.length === 0 ? (
        <EmptyState title={t("landing.liveListingsEmpty")} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {auctions.map((auction) => (
            <Card key={auction.id} className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-lg font-bold text-brand-ink">
                    {getLocalizedCropName(auction, i18n.language)}
                  </h3>
                  <p className="text-xs font-medium text-brand-ink-muted">
                    {auction.approx_location_label}
                  </p>
                  <p className="text-sm text-brand-ink-muted">
                    <QuantityDisplay grams={auction.available_quantity_grams} /> •{" "}
                    <CurrencyDisplay paise={auction.min_bid_paise_per_kg} suffix="/ kg" />
                  </p>
                </div>
                <AuctionStatus status={auction.status} endsAtUtc={auction.ends_at} />
              </div>

              <Button
                className="w-full"
                onClick={() => navigate(`/buyer/auctions?auctionId=${auction.id}`)}
              >
                {t("buyer.openLiveAuctionBtn", "Open Live Auction")}
              </Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function BuyerLiveAuctionsView() {
  const { t, i18n } = useTranslation();
  const catalog = useBuyerAuctionCatalog();
  const { auctions, auctionsQuery, selectedAuctionId, updateParam } = catalog;

  const closingSoonCount = useMemo(() => {
    const twoHoursMs = 2 * 3600_000;
    const now = Date.now();
    return auctions.filter(
      (a) =>
        a.status === "CLOSING" || new Date(a.ends_at).getTime() - now <= twoHoursMs,
    ).length;
  }, [auctions]);

  return (
    <div className="space-y-4 sm:space-y-6">
      <PageHeader
        title={t("nav.buyer.auctions")}
        description={t(
          "buyer.liveAuctionsSubtitle",
          "Monitor active auctions in real time, inspect competing bids, and submit or revise your bid.",
        )}
      />

      <div className="grid grid-cols-3 gap-2 sm:gap-4">
        <StatCard
          label={t("nav.buyer.auctions")}
          value={auctions.length}
          icon={<Gavel className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
        <StatCard
          label={t("nav.buyer.bids")}
          value={auctions.reduce((sum, a) => sum + a.my_bid_revisions.length, 0)}
          icon={<TrendingUp className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
        <StatCard
          label={t("buyer.closingSoonLabel", "Closing Soon")}
          value={closingSoonCount}
          icon={<Shield className="h-4 w-4 sm:h-5 sm:w-5" />}
        />
      </div>

      <AuctionFilterCard catalog={catalog} includeStatus />

      {selectedAuctionId ? <LiveAuctionView auctionId={selectedAuctionId} /> : null}

      {auctionsQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : auctionsQuery.isError ? (
        <ErrorState
          message={auctionsQuery.error.message}
          onRetry={() => void auctionsQuery.refetch()}
        />
      ) : auctions.length === 0 ? (
        <EmptyState title={t("landing.liveListingsEmpty")} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {auctions.map((auction) => {
            const isSelected = selectedAuctionId === auction.id;
            return (
              <Card
                key={auction.id}
                className={`space-y-3 ${isSelected ? "ring-2 ring-brand-primary" : ""}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-lg font-bold text-brand-ink">
                      {getLocalizedCropName(auction, i18n.language)}
                    </h3>
                    <p className="text-xs font-medium text-brand-ink-muted">
                      {auction.approx_location_label}
                    </p>
                    <p className="text-sm text-brand-ink-muted">
                      <QuantityDisplay grams={auction.available_quantity_grams} /> •{" "}
                      <CurrencyDisplay paise={auction.min_bid_paise_per_kg} suffix="/ kg" />
                    </p>
                  </div>
                  <AuctionStatus status={auction.status} endsAtUtc={auction.ends_at} />
                </div>

                <Button
                  className="w-full"
                  variant={isSelected ? "outline" : "default"}
                  onClick={() => updateParam("auctionId", isSelected ? "" : auction.id)}
                >
                  {isSelected
                    ? t("buyer.closeLiveBidBtn", "Hide Live Bid")
                    : t("farmer.viewLiveBidsBtn", "Live Bid")}
                </Button>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

function BuyerBidsView() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const bidsQuery = useMyBidsQuery();
  const bids = bidsQuery.data ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title={t("nav.buyer.bids")}
        description={t(
          "buyer.myBidsSubtitle",
          "Track your bid revisions, reserve eligibility, and allocation outcomes.",
        )}
      />

      {bidsQuery.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : bidsQuery.isError ? (
        <ErrorState
          message={bidsQuery.error.message}
          onRetry={() => void bidsQuery.refetch()}
        />
      ) : bids.length === 0 ? (
        <EmptyState
          title={t("common.noRecords")}
          description={t("buyer.noBidsYet", "You have not placed any bids yet.")}
        />
      ) : (
        <div className="space-y-4">
          {bids.map((item) => (
            <Card key={item.auction_id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-bold text-brand-ink">
                    {getLocalizedCropName(item, i18n.language)} — {item.approx_location_label}
                  </h3>
                  <p className="text-xs text-brand-ink-muted">
                    {t("listing.floorPrice")}:{" "}
                    <CurrencyDisplay paise={item.current_reserve_paise_per_kg} suffix="/ kg" />{" "}
                    • {t("listing.availableQty")}:{" "}
                    <QuantityDisplay grams={item.available_quantity_grams} />
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={item.auction_status} />
                  <StatusBadge
                    status={item.is_eligible_for_reserve ? "CONFIRMED" : "CANCELLED"}
                    labelOverride={
                      item.is_eligible_for_reserve
                        ? t("buyer.eligibleForReserve", "Eligible")
                        : t("buyer.belowReserveOrLate", "Needs Revision")
                    }
                  />
                  <StatusBadge
                    status={
                      item.allocation_outcome === "APPROVED"
                        ? "CONFIRMED"
                        : item.allocation_outcome === "REJECTED"
                          ? "CANCELLED"
                          : "ACTIVE"
                    }
                    labelOverride={item.allocation_outcome}
                  />
                </div>
              </div>

              <div className="rounded-lg border border-brand-border bg-brand-bg p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-brand-ink">
                    {t("buyer.latestBidLabel", "Latest Bid")} (Rev #
                    {item.latest_bid.revision_number}):{" "}
                    <CurrencyDisplay
                      paise={item.latest_bid.bid_price_paise_per_kg}
                      suffix="/ kg"
                    />{" "}
                    × <QuantityDisplay grams={item.latest_bid.requested_quantity_grams} />
                  </span>
                  {item.order_status ? (
                    <span className="font-semibold text-brand-primary">
                      {t("buyer.orderOutcomeLabel", "Order")}: {item.order_status}
                      {item.allocated_quantity_grams ? (
                        <>
                          {" "}
                          (<QuantityDisplay grams={item.allocated_quantity_grams} />)
                        </>
                      ) : null}
                    </span>
                  ) : null}
                </div>
                <ul className="mt-2 space-y-1 text-brand-ink-muted">
                  {item.revisions.map((rev) => (
                    <li key={rev.id}>
                      Rev #{rev.revision_number}:{" "}
                      <CurrencyDisplay paise={rev.bid_price_paise_per_kg} suffix="/ kg" /> •{" "}
                      <QuantityDisplay grams={rev.requested_quantity_grams} /> •{" "}
                      {formatIstDateTime(rev.created_at, i18n.language)}
                    </li>
                  ))}
                </ul>
              </div>

              {(item.auction_status === "OPEN" || item.auction_status === "CLOSING") && (
                <div>
                  <Button
                    size="sm"
                    onClick={() =>
                      navigate(`/buyer/auctions?auctionId=${item.auction_id}`)
                    }
                  >
                    {t("buyer.reviseBidBtn", "Revise Bid")}
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function BuyerCommitmentsView() {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.buyer.commitments")} />
      <OrdersPanel
        role="BUYER"
        filterStatuses={["PENDING_CONFIRMATION", "CONFIRMED", "RECOVERED", "IN_TRANSIT"]}
        title={t("nav.buyer.commitments")}
      />
    </div>
  );
}

function BuyerOrdersView() {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.buyer.orders")} />
      <OrdersPanel role="BUYER" title={t("nav.buyer.orders")} />
    </div>
  );
}

function BuyerReliabilityView() {
  const { t } = useTranslation();
  const relQuery = useMyReliabilityQuery();
  const data = relQuery.data;

  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.buyer.reliability")} />
      {relQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : relQuery.isError ? (
        <ErrorState
          message={relQuery.error.message}
          onRetry={() => void relQuery.refetch()}
        />
      ) : data ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label={t("nav.buyer.reliability")}
              value={
                data.has_sufficient_history
                  ? `${data.reliability_score} / 100`
                  : t("orders.insufficientHistory", "New (insufficient history)")
              }
              icon={<Shield className="h-5 w-5" />}
            />
            <StatCard
              label={t("orders.completedOrdersLabel", "Completed Pickups")}
              value={data.completed_orders}
              icon={<TrendingUp className="h-5 w-5" />}
            />
            <StatCard
              label={t("orders.cancelledOrdersLabel", "Cancellations")}
              value={data.cancelled_orders}
              icon={<Gavel className="h-5 w-5" />}
            />
          </div>
          {!data.has_sufficient_history && (
            <p className="rounded-lg border border-brand-border bg-brand-surface p-3 text-sm text-brand-ink-muted">
              {t(
                "orders.insufficientHistoryNote",
                "At least 3 completed or cancelled orders are needed before an established reliability rating is shown.",
              )}
            </p>
          )}
          {data.events.length === 0 ? (
            <EmptyState title={t("common.noRecords")} />
          ) : (
            <Card className="space-y-2">
              {data.events.map((ev) => (
                <div
                  key={ev.id}
                  className="flex items-center justify-between border-b border-brand-border/60 py-2 text-sm last:border-none"
                >
                  <div>
                    <div className="font-medium text-brand-ink">{ev.event_type}</div>
                    <div className="text-xs text-brand-ink-muted">{ev.reason}</div>
                  </div>
                  <Badge className={ev.score_delta >= 0 ? "bg-green-100 text-green-900" : "bg-red-100 text-red-900"}>
                    {ev.score_delta >= 0 ? `+${ev.score_delta}` : ev.score_delta}
                  </Badge>
                </div>
              ))}
            </Card>
          )}
        </div>
      ) : null}
    </div>
  );
}

export function BuyerDashboard() {
  return (
    <Routes>
      <Route index element={<BuyerNearbyProduceView />} />
      <Route path="auctions" element={<BuyerLiveAuctionsView />} />
      <Route path="bids" element={<BuyerBidsView />} />
      <Route path="commitments" element={<BuyerCommitmentsView />} />
      <Route path="orders" element={<BuyerOrdersView />} />
      <Route path="reliability" element={<BuyerReliabilityView />} />
      <Route path="profile" element={<BuyerProfileView />} />
    </Routes>
  );
}
