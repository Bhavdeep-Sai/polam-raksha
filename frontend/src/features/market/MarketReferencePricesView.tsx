import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { DataTable } from "@/components/common/DataTable";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";
import { useMarketPricesQuery } from "@/hooks/queries";
import { formatIstDateTime } from "@/lib/format";
import { apiClient, ApiError, type MarketPriceResponse } from "@/services/api";

export function MarketReferencePricesView() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const pricesQuery = useMarketPricesQuery();
  const isTelugu = i18n.language.startsWith("te");
  const canSync = user?.role === "ADMIN" || user?.role === "OPERATOR";
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const handleSync = async () => {
    setIsSyncing(true);
    setSyncMessage(null);
    setSyncError(null);
    try {
      const res = await apiClient.syncMarketPrices();
      setSyncMessage(res.message);
      await pricesQuery.refetch();
    } catch (err) {
      setSyncError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.farmer.prices")}
        description="Reference prices are historical/external observations only and are not guaranteed selling prices."
        actions={
          canSync ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isSyncing}
              onClick={() => void handleSync()}
            >
              <RefreshCw
                className={`h-4 w-4 ${isSyncing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              {isSyncing
                ? t("market.syncingBtn", "Syncing...")
                : t("market.syncLiveBtn", "Sync Live Mandi Prices")}
            </Button>
          ) : null
        }
      />

      {syncMessage ? (
        <div
          role="status"
          className="rounded-lg border border-brand-primary/30 bg-brand-muted px-4 py-2.5 text-sm font-medium text-brand-ink"
        >
          {syncMessage}
        </div>
      ) : null}

      {syncError ? <ErrorState message={syncError} /> : null}

      {pricesQuery.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : pricesQuery.isError ? (
        <ErrorState
          message={pricesQuery.error.message}
          onRetry={() => void pricesQuery.refetch()}
        />
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-brand-border bg-brand-surface px-4 py-3 text-xs leading-relaxed text-brand-ink-muted">
            <span className="font-semibold text-brand-ink">
              {t("market.sourceLabel", "Data Source")}:
            </span>{" "}
            {t(
              "market.sourceNotice",
              "Integrated with Government of India AGMARKNET daily mandi prices via",
            )}{" "}
            <a
              href="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-brand-primary underline hover:text-brand-primary-hover"
            >
              data.gov.in (AGMARKNET)
            </a>
            .{" "}
            {pricesQuery.data.some((r) => r.is_simulated) ? (
              <span className="font-semibold text-amber-900">
                {t(
                  "market.simulatedFallbackNotice",
                  "Currently showing simulated demo reference rows while live AGMARKNET sync is unavailable.",
                )}
              </span>
            ) : null}
          </div>

          <Card className="space-y-4">
            <DataTable<MarketPriceResponse>
              columns={[
                {
                  key: "commodity",
                  header: "Commodity",
                  render: (row) =>
                    isTelugu ? row.commodity_name_te : row.commodity_name_en,
                },
                {
                  key: "market",
                  header: "Market",
                  render: (row) => `${row.market_name}, ${row.district}`,
                },
                {
                  key: "price_kg",
                  header: "Normalized / kg",
                  render: (row) => (
                    <CurrencyDisplay paise={row.normalized_price_paise_per_kg} />
                  ),
                },
                {
                  key: "freshness",
                  header: "Freshness",
                  render: (row) => (
                    <StatusBadge
                      status={row.is_stale ? "EXPIRED" : "ACTIVE"}
                      labelOverride={row.is_stale ? "Stale" : "Recent"}
                    />
                  ),
                },
                {
                  key: "observed",
                  header: "Observed (IST)",
                  render: (row) => formatIstDateTime(row.observed_at, i18n.language),
                },
              ]}
              rows={pricesQuery.data}
              getRowKey={(row) => row.id}
              emptyTitle={t("common.noRecords")}
            />
          </Card>
        </div>
      )}
    </div>
  );
}

