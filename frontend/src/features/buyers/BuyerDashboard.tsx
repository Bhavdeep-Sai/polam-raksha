import { Gavel, Shield, TrendingUp } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router-dom";

import { AuctionStatus } from "@/components/common/AuctionStatus";
import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatCard } from "@/components/common/StatCard";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { LiveAuctionView } from "@/features/auctions/LiveAuctionView";
import { ProduceMap } from "@/features/logistics/ProduceMap";
import { OrdersPanel } from "@/features/orders/OrdersPanel";
import { Input } from "@/components/ui/input";
import { useMyReliabilityQuery, useOpenAuctionsQuery } from "@/hooks/queries";
import { getLocalizedCropName } from "@/lib/crop";

function BuyerDiscoveryHome() {
  const { t, i18n } = useTranslation();
  const auctionsQuery = useOpenAuctionsQuery();
  const reliabilityQuery = useMyReliabilityQuery();
  const [selectedAuctionId, setSelectedAuctionId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  const auctions = (auctionsQuery.data ?? []).filter((a) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    const cropLabel = getLocalizedCropName(a, i18n.language).toLowerCase();
    return (
      cropLabel.includes(q) ||
      (a.crop_name_en ?? "").toLowerCase().includes(q) ||
      (a.crop_name_te ?? "").toLowerCase().includes(q) ||
      a.approx_location_label.toLowerCase().includes(q)
    );
  });
  const reliabilityDisplay = reliabilityQuery.data
    ? reliabilityQuery.data.has_sufficient_history
      ? `${reliabilityQuery.data.reliability_score} / 100`
      : t("orders.insufficientHistory", "New (insufficient history)")
    : "...";

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.buyer.discover")}
        description={t("landing.howStep2Body")}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label={t("nav.buyer.auctions")}
          value={auctions.length}
          icon={<Gavel className="h-5 w-5" />}
        />
        <StatCard
          label={t("nav.buyer.bids")}
          value={auctions.reduce((sum, a) => sum + a.my_bid_revisions.length, 0)}
          icon={<TrendingUp className="h-5 w-5" />}
        />
        <StatCard
          label={t("nav.buyer.reliability")}
          value={reliabilityDisplay}
          icon={<Shield className="h-5 w-5" />}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Input
          className="max-w-sm"
          placeholder={t("buyer.searchCropOrLocation", "Search by crop or location...")}
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
      </div>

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
                variant={selectedAuctionId === auction.id ? "outline" : "default"}
                onClick={() =>
                  setSelectedAuctionId(
                    selectedAuctionId === auction.id ? null : auction.id,
                  )
                }
              >
                {t("auction.submitBid")}
              </Button>
            </Card>
          ))}
        </div>
      )}

      {selectedAuctionId ? <LiveAuctionView auctionId={selectedAuctionId} /> : null}
      <ProduceMap />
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
      <Route index element={<BuyerDiscoveryHome />} />
      <Route path="auctions" element={<BuyerDiscoveryHome />} />
      <Route path="bids" element={<BuyerDiscoveryHome />} />
      <Route path="commitments" element={<BuyerCommitmentsView />} />
      <Route path="orders" element={<BuyerOrdersView />} />
      <Route path="reliability" element={<BuyerReliabilityView />} />
    </Routes>
  );
}
