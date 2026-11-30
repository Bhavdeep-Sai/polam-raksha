import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { List, Map as MapIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { DataTable } from "@/components/common/DataTable";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useMapPointsQuery } from "@/hooks/queries";
import { getLocalizedCropName } from "@/lib/crop";
import type { MapPointResponse } from "@/services/api";

interface ProduceMapProps {
  allowedListingIds?: Set<string>;
}

export function ProduceMap({ allowedListingIds }: ProduceMapProps = {}) {
  const { t, i18n } = useTranslation();
  const pointsQuery = useMapPointsQuery();
  const isOnline = typeof navigator !== "undefined" ? navigator.onLine : true;
  const [viewMode, setViewMode] = useState<"map" | "list">(isOnline ? "map" : "list");
  const containerRef = useRef<HTMLDivElement>(null);

  const rawPoints = pointsQuery.data ?? [];
  const points = allowedListingIds
    ? rawPoints.filter((pt) => allowedListingIds.has(pt.listing_id))
    : rawPoints;

  useEffect(() => {
    if (viewMode !== "map" || !containerRef.current || points.length === 0) return;

    const first = points[0];
    if (!first) return;
    const map = L.map(containerRef.current).setView([first.latitude, first.longitude], 10);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    const bounds = L.latLngBounds([]);
    for (const pt of points) {
      const cropName = getLocalizedCropName(
        {
          crop_name_en: pt.crop_name_en ?? "Produce",
          crop_name_te: pt.crop_name_te ?? null,
          crop_name_hi: pt.crop_name_hi ?? null,
          crop_name_ta: pt.crop_name_ta ?? null,
        },
        i18n.language,
      );
      const qtyKg = Math.round(pt.available_quantity_grams / 1000);
      const floorRupees = Math.round(pt.floor_price_paise_per_kg / 100);
      const locationText =
        pt.is_exact && pt.exact_pickup_address ? pt.exact_pickup_address : pt.label;

      L.circleMarker([pt.latitude, pt.longitude], {
        radius: pt.is_exact ? 9 : 12,
        color: pt.is_exact ? "#205438" : "#548C55",
        fillOpacity: 0.55,
      })
        .bindPopup(
          `<strong>${cropName}</strong><br/>${locationText}<br/>${qtyKg} kg • ₹${floorRupees}/kg`,
        )
        .addTo(map);
      bounds.extend([pt.latitude, pt.longitude]);
    }

    if (points.length > 1 && bounds.isValid()) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 12 });
    }

    return () => {
      map.remove();
    };
  }, [viewMode, points, i18n.language]);

  if (pointsQuery.isPending) return <LoadingSkeleton rows={2} />;
  if (pointsQuery.isError) {
    return (
      <ErrorState
        message={pointsQuery.error.message}
        onRetry={() => void pointsQuery.refetch()}
      />
    );
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-brand-ink">
          {isOnline ? t("map.titleOnline") : t("map.titleOffline")}
        </h3>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setViewMode(viewMode === "map" ? "list" : "map")}
        >
          {viewMode === "map" ? (
            <>
              <List className="h-4 w-4" aria-hidden="true" />
              {t("map.listView")}
            </>
          ) : (
            <>
              <MapIcon className="h-4 w-4" aria-hidden="true" />
              {t("map.mapView")}
            </>
          )}
        </Button>
      </div>

      {viewMode === "map" && isOnline ? (
        points.length > 0 ? (
          <div
            ref={containerRef}
            className="h-52 w-full rounded-lg border border-brand-border sm:h-72"
            aria-label="Produce locations map"
          />
        ) : (
          <EmptyState title={t("common.noRecords")} />
        )
      ) : (
        <DataTable<MapPointResponse>
          columns={[
            {
              key: "crop",
              header: t("map.colProduct"),
              render: (row) =>
                getLocalizedCropName(
                  {
                    crop_name_en: row.crop_name_en ?? "Produce",
                    crop_name_te: row.crop_name_te ?? null,
                    crop_name_hi: row.crop_name_hi ?? null,
                    crop_name_ta: row.crop_name_ta ?? null,
                  },
                  i18n.language,
                ),
            },
            {
              key: "label",
              header: t("map.colLocation"),
              render: (row) =>
                row.is_exact && row.exact_pickup_address
                  ? row.exact_pickup_address
                  : row.label,
            },
            {
              key: "qty",
              header: t("map.colAvailable"),
              render: (row) => <QuantityDisplay grams={row.available_quantity_grams} />,
            },
            {
              key: "price",
              header: t("map.colFloorKg"),
              render: (row) => <CurrencyDisplay paise={row.floor_price_paise_per_kg} />,
            },
          ]}
          rows={points}
          getRowKey={(row) => row.listing_id}
          emptyTitle={t("common.noRecords")}
        />
      )}
    </Card>
  );
}

