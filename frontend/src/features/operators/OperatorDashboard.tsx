import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router-dom";
import { z } from "zod";

import { AccessibleFormField } from "@/components/common/AccessibleFormField";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { DataTable } from "@/components/common/DataTable";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { ProduceCard } from "@/components/common/ProduceCard";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  AllocationProposalPanel,
  ReadOnlyAuctionModal,
  ReservePriceModal,
} from "@/features/farmers/ListingManagementControls";
import { ProduceRegistrationForm } from "@/features/listings/ProduceRegistrationForm";
import { OrdersPanel } from "@/features/orders/OrdersPanel";
import {
  useAssistedOnboardMutation,
  useAssistedOverviewQuery,
  useCancelUncommittedMutation,
  useMyListingsQuery,
} from "@/hooks/queries";
import { getLocalizedCropName } from "@/lib/crop";
import { formatIstDateTime } from "@/lib/format";
import { ApiError, type FarmerListingDetailResponse } from "@/services/api";

const onboardSchema = z.object({
  full_name: z.string().min(2),
  preferred_language: z.enum(["te", "en", "hi", "ta"]),
  phone_number: z.string().optional(),
  village: z.string().min(2),
  mandal: z.string().min(2),
  district: z.string().min(2),
  exact_pickup_address: z.string().optional(),
  consent_method: z.enum(["IN_PERSON_VERBAL", "KEYPAD_PIN", "SIGNED_FORM"]),
  consent_confirmed: z.boolean().refine((val) => val === true, {
    message: "Explicit farmer consent is required",
  }),
});

type OnboardValues = z.infer<typeof onboardSchema>;

function OperatorRegisterHome() {
  const { t } = useTranslation();
  const onboardMutation = useAssistedOnboardMutation();
  const [apiError, setApiError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<OnboardValues>({
    resolver: zodResolver(onboardSchema),
    defaultValues: {
      preferred_language: "te",
      mandal: "Unspecified",
      consent_method: "IN_PERSON_VERBAL",
      consent_confirmed: false,
    },
  });

  const onSubmit = async (values: OnboardValues) => {
    setApiError(null);
    setSuccessMsg(null);
    try {
      await onboardMutation.mutateAsync({
        full_name: values.full_name,
        preferred_language: values.preferred_language,
        phone_number: values.phone_number?.trim() ? values.phone_number.trim() : null,
        village: values.village,
        mandal: values.mandal,
        district: values.district,
        exact_pickup_address: values.exact_pickup_address?.trim() || null,
        consent_method: values.consent_method,
        consent_confirmed: values.consent_confirmed,
      });
      setSuccessMsg(t("operatorForm.onboardSuccess"));
      reset();
    } catch (err) {
      setApiError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("operatorForm.onboardTitle")}
        description={t("operatorForm.onboardSubtitle")}
      />

      {apiError ? <ErrorState message={apiError} /> : null}
      {successMsg ? (
        <Card className="border-green-800/30 bg-green-100 text-green-950">
          <p className="font-semibold">{successMsg}</p>
        </Card>
      ) : null}

      <Card>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <AccessibleFormField
              id="op-farmer-name"
              label={t("auth.fullNameLabel")}
              error={errors.full_name?.message}
              required
            >
              <Input id="op-farmer-name" {...register("full_name")} />
            </AccessibleFormField>

            <AccessibleFormField
              id="op-farmer-lang"
              label={t("operatorForm.preferredLangLabel")}
            >
              <select
                id="op-farmer-lang"
                className="min-h-11 w-full rounded-lg border-2 border-brand-border bg-white px-3 py-2 text-base text-brand-ink"
                {...register("preferred_language")}
              >
                <option value="te">తెలుగు</option>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="ta">தமிழ்</option>
              </select>
            </AccessibleFormField>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <AccessibleFormField id="op-farmer-phone" label={t("auth.phoneLabel")}>
              <Input id="op-farmer-phone" type="tel" {...register("phone_number")} />
            </AccessibleFormField>

            <AccessibleFormField
              id="op-farmer-village"
              label={t("auth.villageLabel")}
              error={errors.village?.message}
              required
            >
              <Input id="op-farmer-village" {...register("village")} />
            </AccessibleFormField>

            <AccessibleFormField
              id="op-farmer-district"
              label={t("auth.districtLabel")}
              error={errors.district?.message}
              required
            >
              <Input id="op-farmer-district" {...register("district")} />
            </AccessibleFormField>
          </div>

          <AccessibleFormField
            id="op-consent-method"
            label={t("operatorForm.consentMethodLabel")}
          >
            <select
              id="op-consent-method"
              className="min-h-11 w-full rounded-lg border-2 border-brand-border bg-white px-3 py-2 text-base text-brand-ink"
              {...register("consent_method")}
            >
              <option value="IN_PERSON_VERBAL">{t("operatorForm.consentVerbal")}</option>
              <option value="KEYPAD_PIN">{t("operatorForm.consentPin")}</option>
              <option value="SIGNED_FORM">{t("operatorForm.consentSigned")}</option>
            </select>
          </AccessibleFormField>

          <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border border-brand-border bg-brand-bg px-3 py-2 text-sm font-medium text-brand-ink">
            <input
              type="checkbox"
              className="h-5 w-5 accent-brand-primary"
              {...register("consent_confirmed")}
            />
            <span>{t("operatorForm.consentCheckbox")}</span>
          </label>
          {errors.consent_confirmed ? (
            <p role="alert" className="text-sm font-medium text-red-800">
              {errors.consent_confirmed.message}
            </p>
          ) : null}

          <Button type="submit" disabled={isSubmitting}>
            {t("operatorForm.submitOnboard")}
          </Button>
        </form>
      </Card>
    </div>
  );
}

function OperatorListProduceView() {
  const { t } = useTranslation();
  const overviewQuery = useAssistedOverviewQuery();
  const [selectedFarmerId, setSelectedFarmerId] = useState<string>("");

  const farmers = overviewQuery.data?.farmers ?? [];
  const activeFarmerId = selectedFarmerId || farmers[0]?.farmer_id || "";

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.operator.listProduce")} />

      {overviewQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : overviewQuery.isError ? (
        <ErrorState
          message={overviewQuery.error.message}
          onRetry={() => void overviewQuery.refetch()}
        />
      ) : farmers.length === 0 ? (
        <EmptyState title={t("operatorForm.noFarmers")} />
      ) : (
        <div className="space-y-5">
          <Card>
            <AccessibleFormField
              id="op-select-farmer"
              label={t("operatorForm.selectFarmerLabel")}
              required
            >
              <select
                id="op-select-farmer"
                value={activeFarmerId}
                onChange={(e) => setSelectedFarmerId(e.target.value)}
                className="min-h-11 w-full rounded-lg border-2 border-brand-border bg-white px-3 py-2 text-base text-brand-ink"
              >
                {farmers.map((f) => (
                  <option key={f.farmer_id} value={f.farmer_id}>
                    {f.full_name} — {f.village}, {f.district}
                  </option>
                ))}
              </select>
            </AccessibleFormField>
          </Card>

          {activeFarmerId ? (
            <OperatorFarmerListingsWorkspace
              farmerId={activeFarmerId}
              farmerLabel={
                farmers.find((f) => f.farmer_id === activeFarmerId)
                  ? `${farmers.find((f) => f.farmer_id === activeFarmerId)!.full_name} — ${farmers.find((f) => f.farmer_id === activeFarmerId)!.village}, ${farmers.find((f) => f.farmer_id === activeFarmerId)!.district}`
                  : activeFarmerId
              }
            />
          ) : null}
        </div>
      )}
    </div>
  );
}

function OperatorFarmerListingsWorkspace({
  farmerId,
  farmerLabel,
}: {
  farmerId: string;
  farmerLabel: string;
}) {
  const { t, i18n } = useTranslation();
  const listingsQuery = useMyListingsQuery(farmerId);
  const cancelMutation = useCancelUncommittedMutation();
  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
  const [editPriceListing, setEditPriceListing] =
    useState<FarmerListingDetailResponse | null>(null);
  const [viewAuctionId, setViewAuctionId] = useState<string | null>(null);

  const listings = listingsQuery.data ?? [];

  const handleConfirmCancel = async () => {
    if (!cancelTargetId) return;
    await cancelMutation.mutateAsync(cancelTargetId);
    setCancelTargetId(null);
  };

  return (
    <div className="space-y-6">
      <div
        role="status"
        className="rounded-lg border-2 border-brand-primary/30 bg-brand-muted/60 px-4 py-3 text-sm font-bold text-brand-ink"
      >
        {t("operator.currentlyAssistingBanner", "Currently Assisting Farmer")}:{" "}
        <span className="text-brand-primary">{farmerLabel}</span>
      </div>
      <ProduceRegistrationForm farmerId={farmerId} consentConfirmed />

      <section className="space-y-3">
        <h3 className="text-lg font-bold text-brand-ink">
          {t("operator.farmerListingsHeading", "Assigned Farmer Listings & Proposals")}
        </h3>

        {listingsQuery.isPending ? (
          <LoadingSkeleton rows={2} />
        ) : listingsQuery.isError ? (
          <ErrorState
            message={listingsQuery.error.message}
            onRetry={() => void listingsQuery.refetch()}
          />
        ) : listings.length === 0 ? (
          <EmptyState title={t("landing.liveListingsEmpty")} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {listings.map((item) => (
              <ProduceCard
                key={item.id}
                title={getLocalizedCropName(item, i18n.language)}
                status={item.status}
                availableGrams={item.available_quantity_grams}
                floorPricePaisePerKg={item.floor_price_paise_per_kg}
                approxLocation={item.approx_location_label}
                spoilageDeadlineUtc={item.spoilage_deadline_at}
                isSimulated={item.is_simulated}
                actions={
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-2">
                      {item.status === "ACTIVE" &&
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
                          {t("farmer.viewLiveBidsBtn", "View Live Bids")}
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
                    {item.auction_id ? (
                      <AllocationProposalPanel
                        auctionId={item.auction_id}
                        isOperator
                      />
                    ) : null}
                  </div>
                }
              />
            ))}
          </div>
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

function OperatorOrdersView() {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.operator.orders", "Assisted Orders")} />
      <OrdersPanel role="OPERATOR" title={t("nav.operator.orders", "Assisted Orders")} />
    </div>
  );
}

function OperatorHistoryView() {
  const { t, i18n } = useTranslation();
  const overviewQuery = useAssistedOverviewQuery();
  const farmerNameMap = new Map(
    (overviewQuery.data?.farmers ?? []).map((f) => [f.farmer_id, f.full_name]),
  );

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.operator.history")} />
      {overviewQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : overviewQuery.isError ? (
        <ErrorState
          message={overviewQuery.error.message}
          onRetry={() => void overviewQuery.refetch()}
        />
      ) : (
        <DataTable
          columns={[
            { key: "action", header: "Action", render: (row) => row.action },
            {
              key: "farmer",
              header: t("operator.auditFarmerCol", "Farmer"),
              render: (row) =>
                row.acting_as_farmer_id
                  ? farmerNameMap.get(row.acting_as_farmer_id) ??
                    row.acting_as_farmer_id
                  : "—",
            },
            {
              key: "resource",
              header: "Resource",
              render: (row) => `${row.resource_type} (${row.resource_id ?? "—"})`,
            },
            {
              key: "created_at",
              header: "Time (IST)",
              render: (row) => formatIstDateTime(row.created_at, i18n.language),
            },
          ]}
          rows={overviewQuery.data.audit_history}
          getRowKey={(row) => row.id}
          emptyTitle={t("common.noRecords")}
        />
      )}
    </div>
  );
}

export function OperatorDashboard() {
  return (
    <Routes>
      <Route index element={<OperatorRegisterHome />} />
      <Route path="list-produce" element={<OperatorListProduceView />} />
      <Route path="orders" element={<OperatorOrdersView />} />
      <Route path="history" element={<OperatorHistoryView />} />
    </Routes>
  );
}
