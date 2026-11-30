import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { ErrorState } from "@/components/common/ErrorState";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LiveAuctionView } from "@/features/auctions/LiveAuctionView";
import {
  useApproveAllocationMutation,
  useAuctionAllocationsQuery,
  useRejectAllocationMutation,
  useRunAllocationMutation,
  useUpdateListingMutation,
} from "@/hooks/queries";
import { formatIstDateTime } from "@/lib/format";
import { ApiError, type FarmerListingDetailResponse } from "@/services/api";

interface AllocationProposalPanelProps {
  auctionId: string;
  isOperator?: boolean;
}

export function AllocationProposalPanel({
  auctionId,
  isOperator = false,
}: AllocationProposalPanelProps) {
  const { t, i18n } = useTranslation();
  const runsQuery = useAuctionAllocationsQuery(auctionId);
  const runMutation = useRunAllocationMutation(auctionId);
  const approveMutation = useApproveAllocationMutation(auctionId);
  const rejectMutation = useRejectAllocationMutation(auctionId);

  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [rejectTargetRunId, setRejectTargetRunId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [panelError, setPanelError] = useState<string | null>(null);
  const [panelSuccess, setPanelSuccess] = useState<string | null>(null);

  const latestRun = runsQuery.data?.[0];

  const handleRun = async (strategy: "REVENUE_FIRST" | "RESCUE_FIRST") => {
    setPanelError(null);
    setPanelSuccess(null);
    try {
      await runMutation.mutateAsync({
        strategy,
        min_net_revenue_paise: 0,
        time_limit_seconds: 2.0,
      });
    } catch (err) {
      setPanelError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  const handleApprove = async (runId: string) => {
    setPanelError(null);
    setPanelSuccess(null);
    if (isOperator && !consentConfirmed) {
      setPanelError(
        t(
          "operator.consentRequiredForAction",
          "Confirm explicit farmer consent before approving or rejecting a proposal.",
        ),
      );
      return;
    }
    try {
      await approveMutation.mutateAsync({
        runId,
        consentConfirmed: isOperator ? consentConfirmed : undefined,
      });
      setPanelSuccess(
        t("farmer.allocationApprovedSuccess", "Allocation proposal approved and orders created."),
      );
    } catch (err) {
      setPanelError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  const handleConfirmReject = async () => {
    if (!rejectTargetRunId) return;
    setPanelError(null);
    setPanelSuccess(null);
    if (isOperator && !consentConfirmed) {
      setPanelError(
        t(
          "operator.consentRequiredForAction",
          "Confirm explicit farmer consent before approving or rejecting a proposal.",
        ),
      );
      setRejectTargetRunId(null);
      return;
    }
    try {
      await rejectMutation.mutateAsync({
        runId: rejectTargetRunId,
        reason: rejectReason.trim() || undefined,
        consentConfirmed: isOperator ? consentConfirmed : undefined,
      });
      setPanelSuccess(
        t("farmer.allocationRejectedSuccess", "Allocation proposal rejected. Inventory preserved."),
      );
      setRejectReason("");
      setRejectTargetRunId(null);
    } catch (err) {
      setPanelError(err instanceof ApiError ? err.message : t("common.errorTitle"));
      setRejectTargetRunId(null);
    }
  };

  return (
    <div className="space-y-3 border-t border-brand-border pt-3">
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          disabled={runMutation.isPending}
          onClick={() => void handleRun("REVENUE_FIRST")}
        >
          {t("nav.farmer.offers")} (Revenue-First)
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={runMutation.isPending}
          onClick={() => void handleRun("RESCUE_FIRST")}
        >
          {t("nav.farmer.offers")} (Rescue-First)
        </Button>
      </div>

      {panelError ? <ErrorState message={panelError} /> : null}
      {panelSuccess ? (
        <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
          {panelSuccess}
        </div>
      ) : null}

      {latestRun ? (
        <div className="space-y-2 rounded-lg border border-brand-border bg-brand-bg p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-brand-ink">
              {latestRun.solver_status} •{" "}
              <CurrencyDisplay paise={latestRun.estimated_net_revenue_paise} /> •{" "}
              <QuantityDisplay
                grams={latestRun.allocations.reduce(
                  (sum, a) => sum + a.allocated_quantity_grams,
                  0,
                )}
              />
            </span>
            <StatusBadge
              status={
                latestRun.is_approved
                  ? "CONFIRMED"
                  : latestRun.is_rejected
                    ? "CANCELLED"
                    : "ACTIVE"
              }
              labelOverride={
                latestRun.is_approved
                  ? t("farmer.proposalApprovedBadge", "Approved")
                  : latestRun.is_rejected
                    ? t("farmer.proposalRejectedBadge", "Rejected")
                    : t("farmer.proposalPendingBadge", "Pending Review")
              }
            />
          </div>

          {latestRun.is_rejected && latestRun.rejected_at ? (
            <p className="text-xs text-rose-800">
              {t("farmer.rejectedAtLabel", "Rejected at")}:{" "}
              {formatIstDateTime(latestRun.rejected_at, i18n.language)}
              {latestRun.rejection_reason ? ` — ${latestRun.rejection_reason}` : ""}
            </p>
          ) : null}

          {latestRun.allocations.length > 0 ? (
            <div className="space-y-2 rounded border border-brand-border/70 bg-white p-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-brand-ink">
                <span>
                  {latestRun.strategy === "RESCUE_FIRST"
                    ? t(
                        "farmer.rescueFirstNote",
                        "Rescue-First: Maximizes kg recovered before spoilage deadline.",
                      )
                    : t(
                        "farmer.revenueFirstNote",
                        "Revenue-First: Maximizes net farm-gate proceeds.",
                      )}
                </span>
                <span className="text-emerald-800">
                  {t("farmer.zeroTransportDeduction", "₹0 transport deducted from farmer")}
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-brand-border text-brand-ink-muted">
                      <th className="py-1 pr-2">{t("farmer.buyerCol", "Buyer")}</th>
                      <th className="py-1 pr-2">{t("farmer.allocatedCol", "Allocated")}</th>
                      <th className="py-1 pr-2">{t("farmer.priceCol", "Farm-Gate Price")}</th>
                      <th className="py-1">{t("farmer.proceedsCol", "Est. Proceeds")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {latestRun.allocations.map((alloc) => (
                      <tr key={alloc.id} className="border-b border-brand-border/40 last:border-none">
                        <td className="py-1 pr-2 font-medium text-brand-ink">
                          {`Buyer #${alloc.buyer_id.slice(0, 8)}`}
                        </td>
                        <td className="py-1 pr-2">
                          <QuantityDisplay grams={alloc.allocated_quantity_grams} />
                        </td>
                        <td className="py-1 pr-2">
                          <CurrencyDisplay paise={alloc.unit_price_paise_per_kg} suffix="/ kg" />
                        </td>
                        <td className="py-1 font-semibold">
                          <CurrencyDisplay
                            paise={Math.round(
                              (alloc.allocated_quantity_grams / 1000) * alloc.unit_price_paise_per_kg,
                            )}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          <ul className="list-disc space-y-1 pl-4 text-brand-ink-muted">
            {latestRun.explanations.map((line, idx) => (
              <li key={idx}>{line}</li>
            ))}
          </ul>

          {!latestRun.is_approved &&
          !latestRun.is_rejected &&
          latestRun.allocations.length > 0 ? (
            <div className="space-y-2 border-t border-brand-border/60 pt-2">
              {isOperator ? (
                <label className="flex items-center gap-2 text-xs font-medium text-brand-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-brand-border"
                    checked={consentConfirmed}
                    onChange={(e) => setConsentConfirmed(e.target.checked)}
                  />
                  <span>
                    {t(
                      "operator.consentConfirmedLabel",
                      "Farmer explicitly consented to this allocation decision",
                    )}
                  </span>
                </label>
              ) : null}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={approveMutation.isPending || rejectMutation.isPending}
                  onClick={() => void handleApprove(latestRun.id)}
                >
                  {t("farmer.approveProposalBtn", "Approve Proposal")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={approveMutation.isPending || rejectMutation.isPending}
                  onClick={() => setRejectTargetRunId(latestRun.id)}
                >
                  {t("farmer.rejectProposalBtn", "Reject Proposal")}
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      <ConfirmDialog
        open={rejectTargetRunId !== null}
        title={t("farmer.rejectProposalTitle", "Reject Allocation Proposal")}
        description={t(
          "farmer.rejectProposalConfirm",
          "Rejecting this proposal preserves your unsold produce and bid history without creating orders.",
        )}
        destructive
        onConfirm={() => void handleConfirmReject()}
        onCancel={() => setRejectTargetRunId(null)}
      >
        <div className="space-y-1">
          <label
            htmlFor="reject-proposal-reason"
            className="text-xs font-semibold text-brand-ink"
          >
            {t("farmer.rejectReasonLabel", "Optional reason")}
          </label>
          <Input
            id="reject-proposal-reason"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder={t(
              "farmer.rejectReasonPlaceholder",
              "e.g., Price too low or waiting for better pickup",
            )}
          />
        </div>
      </ConfirmDialog>
    </div>
  );
}

interface ReservePriceModalProps {
  listing: FarmerListingDetailResponse | null;
  onClose: () => void;
}

export function ReservePriceModal({ listing, onClose }: ReservePriceModalProps) {
  const { t, i18n } = useTranslation();
  const updateMutation = useUpdateListingMutation();
  const [priceRupees, setPriceRupees] = useState<string>(
    listing ? (listing.floor_price_paise_per_kg / 100).toFixed(2) : "",
  );
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!listing) return null;

  const parsedRupees = Number(priceRupees);
  const isValid = Number.isFinite(parsedRupees) && parsedRupees > 0;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!isValid) {
      setErrorMsg(t("farmer.invalidReservePrice", "Enter a valid positive price per kg."));
      return;
    }
    try {
      await updateMutation.mutateAsync({
        listingId: listing.id,
        payload: {
          floor_price_paise_per_kg: Math.round(parsedRupees * 100),
        },
      });
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="reserve-price-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-md space-y-4 rounded-xl border border-brand-border bg-white p-6 shadow-xl">
        <div className="space-y-1">
          <h3 id="reserve-price-modal-title" className="text-lg font-bold text-brand-ink">
            {t("farmer.editReservePriceTitle", "Edit Reserve Price")} —{" "}
            {getListingTitle(listing, i18n.language)}
          </h3>
          <p className="text-xs text-brand-ink-muted">
            {t("farmer.currentReserveLabel", "Current reserve")}:{" "}
            <CurrencyDisplay paise={listing.floor_price_paise_per_kg} suffix="/ kg" />
          </p>
        </div>

        {errorMsg ? <ErrorState message={errorMsg} /> : null}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <div className="space-y-1">
            <label
              htmlFor="new-reserve-price-input"
              className="text-sm font-semibold text-brand-ink"
            >
              {t("farmer.newReservePriceLabel", "New Reserve Price (₹ / kg)")}
            </label>
            <Input
              id="new-reserve-price-input"
              type="number"
              step="0.5"
              min="1"
              value={priceRupees}
              onChange={(e) => setPriceRupees(e.target.value)}
              required
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={updateMutation.isPending || !isValid}>
              {t("farmer.saveReservePriceBtn", "Save Reserve Price")}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

function getListingTitle(listing: FarmerListingDetailResponse, lang: string): string {
  if (lang.startsWith("te") && listing.crop_name_te) return listing.crop_name_te;
  if (lang.startsWith("hi") && listing.crop_name_hi) return listing.crop_name_hi;
  if (lang.startsWith("ta") && listing.crop_name_ta) return listing.crop_name_ta;
  return listing.crop_name_en ?? listing.crop_code ?? listing.crop_id;
}

interface ReadOnlyAuctionModalProps {
  auctionId: string | null;
  onClose: () => void;
}

export function ReadOnlyAuctionModal({ auctionId, onClose }: ReadOnlyAuctionModalProps) {
  const { t } = useTranslation();
  if (!auctionId) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("farmer.liveAuctionBidsTitle", "Live Auction & Bids")}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-brand-border bg-white p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between gap-2">
          <h3 className="text-lg font-bold text-brand-ink">
            {t("farmer.liveAuctionBidsTitle", "Live Auction & Bids")}
          </h3>
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            {t("common.close", "Close")}
          </Button>
        </div>
        <LiveAuctionView auctionId={auctionId} readOnly />
      </div>
    </div>
  );
}
