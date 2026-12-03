import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  useCancelOrderMutation,
  useCollectOrderMutation,
  useConfirmOrderMutation,
  useDisputeOrderMutation,
  useMyOrdersQuery,
  usePaymentAckMutation,
} from "@/hooks/queries";
import { formatIstDateTime } from "@/lib/format";
import { formatHumanLabel } from "@/lib/status";
import { getLocalizedCropName } from "@/lib/crop";
import { ApiError, type OrderStatus, type OrderSummaryResponse } from "@/services/api";

interface OrdersPanelProps {
  role: "FARMER" | "BUYER" | "OPERATOR";
  filterStatuses?: OrderStatus[];
  title?: string;
}

export function OrdersPanel({ role, filterStatuses, title }: OrdersPanelProps) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const ordersQuery = useMyOrdersQuery();
  const confirmMutation = useConfirmOrderMutation();
  const cancelMutation = useCancelOrderMutation();
  const collectMutation = useCollectOrderMutation();
  const paymentMutation = usePaymentAckMutation();
  const disputeMutation = useDisputeOrderMutation();

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [collectKgMap, setCollectKgMap] = useState<Record<string, string>>({});
  const [cancelReasonMap, setCancelReasonMap] = useState<Record<string, string>>({});
  const [paymentMethodMap, setPaymentMethodMap] = useState<Record<string, "CASH" | "UPI">>({});
  const [paymentRefMap, setPaymentRefMap] = useState<Record<string, string>>({});
  const [disputeReasonMap, setDisputeReasonMap] = useState<Record<string, string>>({});

  const orders = (ordersQuery.data ?? []).filter(
    (o) => !filterStatuses || filterStatuses.includes(o.status),
  );

  const runAction = async (fn: () => Promise<unknown>, successText: string) => {
    setFeedback(null);
    setErrorMsg(null);
    try {
      await fn();
      setFeedback(successText);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      void queryClient.invalidateQueries({ queryKey: ["listings"] });
      void queryClient.invalidateQueries({ queryKey: ["auctions"] });
    }
  };

  const handleCancelOrder = async (order: OrderSummaryResponse) => {
    const reason = (cancelReasonMap[order.id] ?? "").trim() || "Buyer unable to complete pickup";
    setFeedback(null);
    setErrorMsg(null);
    try {
      const res = await cancelMutation.mutateAsync({ orderId: order.id, payload: { reason } });
      const recMsg = res.recovery?.message ? ` ${res.recovery.message}` : "";
      setFeedback(`${t("orders.cancelledSuccess", "Order cancelled.")}${recMsg}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <Card className="space-y-4">
      <div className="space-y-1">
        <h3 className="text-base font-bold text-brand-ink">
          {title ?? t("orders.title", "Orders & Pickup Tracking")}
        </h3>
        <p className="text-xs text-brand-ink-muted">
          {t(
            "orders.farmGateRuleNote",
            "Farm-gate pricing: buyers arrange & pay transport; farmer receives agreed price × collected kg.",
          )}
        </p>
      </div>

      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-green-700/30 bg-green-50 p-3 text-sm text-green-900"
        >
          {feedback}
        </div>
      )}
      {errorMsg && (
        <div
          role="alert"
          className="rounded-lg border border-red-700/30 bg-red-50 p-3 text-sm text-red-900"
        >
          {errorMsg}
        </div>
      )}

      {ordersQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : ordersQuery.isError ? (
        <ErrorState
          message={ordersQuery.error.message}
          onRetry={() => void ordersQuery.refetch()}
        />
      ) : orders.length === 0 ? (
        <EmptyState
          title={t("orders.emptyTitle", "No orders yet")}
          description={t(
            "orders.emptyDescription",
            "Orders appear here once an auction closes and offers are approved.",
          )}
        />
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const allocatedKg = order.quantity_grams / 1000;
            const collectKgVal = collectKgMap[order.id] ?? String(allocatedKg);
            const payMethod = paymentMethodMap[order.id] ?? "UPI";
            const payRef = paymentRefMap[order.id] ?? "";
            const disputeText = disputeReasonMap[order.id] ?? "";
            const isOverduePending =
              order.status === "PENDING_CONFIRMATION" &&
              new Date(order.pickup_deadline_at).getTime() <= Date.now();
            const displayStatus = isOverduePending ? "EXPIRED" : order.status;

            return (
              <div
                key={order.id}
                className="space-y-3 rounded-lg border border-brand-border bg-brand-surface p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2 font-semibold text-brand-ink">
                      <span>{getLocalizedCropName(order, i18n.language)} •</span>
                      <QuantityDisplay grams={order.quantity_grams} />
                      <span>@</span>
                      <CurrencyDisplay paise={order.unit_price_paise_per_kg} />
                      <span>/kg</span>
                      {order.recovered_from_order_id && (
                        <Badge className="bg-amber-100 text-amber-900">
                          {t("orders.recoveryOrderBadge", "Recovery Allocation")}
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-brand-ink-muted">
                      {t("orders.totalPayable", "Farm-gate total")}:{" "}
                      <strong className="text-brand-ink">
                        <CurrencyDisplay paise={order.total_amount_paise} />
                      </strong>{" "}
                      • {t("orders.pickupBy", "Pickup by")}:{" "}
                      {formatIstDateTime(order.pickup_deadline_at, i18n.language)}
                    </p>
                    {order.collected_quantity_grams != null && (
                      <p className="text-xs font-medium text-green-800">
                        {t("orders.collectedLabel", "Collected")}:{" "}
                        <QuantityDisplay grams={order.collected_quantity_grams} />
                      </p>
                    )}
                    <p className="text-xs text-brand-ink-muted">
                      {t("orders.paymentStatusLabel", "Payment")}:{" "}
                      {t(`status.${order.payment_status}`, {
                        defaultValue: formatHumanLabel(order.payment_status),
                      })}
                      {order.payment_method
                        ? ` (${formatHumanLabel(order.payment_method)})`
                        : ""}
                      {order.payment_reference ? ` • Ref: ${order.payment_reference}` : ""}
                    </p>
                  </div>
                  <StatusBadge status={displayStatus} />
                </div>

                {/* Buyer Actions */}
                {role === "BUYER" && order.status === "PENDING_CONFIRMATION" && !isOverduePending && (
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      disabled={confirmMutation.isPending}
                      onClick={() =>
                        void runAction(
                          () => confirmMutation.mutateAsync(order.id),
                          t("orders.confirmedSuccess", "Order pickup confirmed."),
                        )
                      }
                    >
                      {t("orders.confirmPickupBtn", "Confirm Pickup")}
                    </Button>
                  </div>
                )}

                {isOverduePending && (
                  <p className="text-xs font-medium text-amber-800">
                    {t(
                      "orders.deadlinePassedAutoDeclined",
                      "Pickup deadline has passed; order automatically declined and inventory released.",
                    )}
                  </p>
                )}

                {role === "BUYER" &&
                  !isOverduePending &&
                  ["PENDING_CONFIRMATION", "CONFIRMED", "RECOVERED"].includes(order.status) && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Input
                        className="max-w-xs"
                        placeholder={t(
                          "orders.cancelReasonPlaceholder",
                          "Cancellation reason (min 3 chars)",
                        )}
                        value={cancelReasonMap[order.id] ?? ""}
                        onChange={(e) =>
                          setCancelReasonMap((m) => ({ ...m, [order.id]: e.target.value }))
                        }
                      />
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={cancelMutation.isPending}
                        onClick={() => void handleCancelOrder(order)}
                      >
                        {t("orders.cancelOrderBtn", "Cancel Order")}
                      </Button>
                    </div>
                  )}

                {/* Farmer / Operator Collection Action */}
                {(role === "FARMER" || role === "OPERATOR") &&
                  ["CONFIRMED", "RECOVERED", "IN_TRANSIT"].includes(order.status) && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Input
                        type="number"
                        step="0.5"
                        min="0.5"
                        max={allocatedKg}
                        className="w-32"
                        aria-label={t("orders.collectedKgLabel", "Collected kg")}
                        value={collectKgVal}
                        onChange={(e) =>
                          setCollectKgMap((m) => ({ ...m, [order.id]: e.target.value }))
                        }
                      />
                      <Button
                        type="button"
                        size="sm"
                        disabled={collectMutation.isPending}
                        onClick={() =>
                          void runAction(
                            () =>
                              collectMutation.mutateAsync({
                                orderId: order.id,
                                payload: {
                                  collected_quantity_grams: Math.round(
                                    Number(collectKgVal) * 1000,
                                  ),
                                },
                              }),
                            t("orders.collectionRecorded", "Produce collection recorded."),
                          )
                        }
                      >
                        {t("orders.recordCollectionBtn", "Record Collection (kg)")}
                      </Button>
                    </div>
                  )}

                {/* Self-Reported Payment Acknowledgement */}
                {["CONFIRMED", "RECOVERED", "IN_TRANSIT", "COLLECTED"].includes(order.status) && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-brand-border/60 pt-2">
                    <Select
                      className="w-28"
                      value={payMethod}
                      onChange={(val) =>
                        setPaymentMethodMap((m) => ({
                          ...m,
                          [order.id]: val as "CASH" | "UPI",
                        }))
                      }
                      options={[
                        { value: "UPI", label: "UPI" },
                        { value: "CASH", label: "Cash" },
                      ]}
                    />
                    <Input
                      className="max-w-[180px]"
                      placeholder={t("orders.paymentRefPlaceholder", "UPI ref / note")}
                      value={payRef}
                      onChange={(e) =>
                        setPaymentRefMap((m) => ({ ...m, [order.id]: e.target.value }))
                      }
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={paymentMutation.isPending}
                      onClick={() =>
                        void runAction(
                          () =>
                            paymentMutation.mutateAsync({
                              orderId: order.id,
                              payload: {
                                payment_method: payMethod,
                                amount_paise: order.total_amount_paise,
                                reference: payRef || undefined,
                              },
                            }),
                          t(
                            "orders.paymentAckSaved",
                            "Self-reported payment acknowledgement saved.",
                          ),
                        )
                      }
                    >
                      {role === "FARMER" || role === "OPERATOR"
                        ? t("orders.ackPaymentFarmerBtn", "Acknowledge Payment")
                        : t("orders.reportPaymentBuyerBtn", "Report Payment")}
                    </Button>
                  </div>
                )}

                {/* Dispute */}
                {order.status !== "CANCELLED_BY_BUYER" && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Input
                      className="max-w-xs"
                      placeholder={t("orders.disputePlaceholder", "Raise dispute reason...")}
                      value={disputeText}
                      onChange={(e) =>
                        setDisputeReasonMap((m) => ({ ...m, [order.id]: e.target.value }))
                      }
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={disputeMutation.isPending || disputeText.trim().length < 5}
                      onClick={() =>
                        void runAction(
                          () =>
                            disputeMutation.mutateAsync({
                              orderId: order.id,
                              payload: { reason: disputeText.trim() },
                            }),
                          t("orders.disputeSubmitted", "Dispute submitted for admin review."),
                        )
                      }
                    >
                      {t("orders.raiseDisputeBtn", "Raise Dispute")}
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
