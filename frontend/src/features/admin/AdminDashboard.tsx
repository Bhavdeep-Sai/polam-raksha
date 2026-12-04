import {
  Activity,
  CheckCircle2,
  Gavel,
  Package,
  ShieldAlert,
  Sprout,
  Users,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router-dom";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { CurrencyDisplay } from "@/components/common/CurrencyDisplay";
import { DataTable } from "@/components/common/DataTable";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { QuantityDisplay } from "@/components/common/QuantityDisplay";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { AdminCropsView } from "@/features/admin/AdminCropsView";
import { DemoControlPanel } from "@/features/admin/DemoControlPanel";
import { ImpactAnalyticsView } from "@/features/analytics/ImpactAnalyticsView";
import { SystemStatusPage } from "@/features/system/SystemStatusPage";
import { NotificationCenter } from "@/features/notifications/NotificationCenter";
import {
  useAdminAuctionsQuery,
  useAdminAuditEventsQuery,
  useAdminDisputesQuery,
  useAdminFailedCollectionsQuery,
  useAdminOverviewQuery,
  useAdminRecoveriesQuery,
  useAdminUsersQuery,
  useCropsQuery,
  useOperatorPermissionsQuery,
  useResolveDisputeMutation,
  useRevokeOperatorPermissionMutation,
  useUpdateAdminUserStatusMutation,
  useVerifyBuyerMutation,
} from "@/hooks/queries";
import { getLocalizedCropName } from "@/lib/crop";
import { formatIstDateTime } from "@/lib/format";
import {
  ApiError,
  type AdminAuctionSummary,
  type AdminFailedCollectionSummary,
  type AdminRecoverySummary,
  type AdminUserSummary,
  type AuditEventSummary,
  type DisputeCaseSummary,
  type OperatorPermissionSummary,
} from "@/services/api";

function AdminOperationsView() {
  const { t } = useTranslation();
  const overviewQuery = useAdminOverviewQuery();
  const usersQuery = useAdminUsersQuery();
  const permsQuery = useOperatorPermissionsQuery();
  const disputesQuery = useAdminDisputesQuery();
  const verifyBuyer = useVerifyBuyerMutation();
  const updateUserStatus = useUpdateAdminUserStatusMutation();
  const revokePerm = useRevokeOperatorPermissionMutation();
  const resolveDispute = useResolveDisputeMutation();

  const [userSearch, setUserSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [verificationFilter, setVerificationFilter] = useState("");
  const [statusTarget, setStatusTarget] = useState<{
    user: AdminUserSummary;
    action: "ACTIVATE" | "DEACTIVATE" | "REJECT_OPERATOR";
  } | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [userActionError, setUserActionError] = useState<string | null>(null);

  const ov = overviewQuery.data;

  const pendingOperators = useMemo(
    () =>
      (usersQuery.data ?? []).filter(
        (u) => u.role === "OPERATOR" && !u.is_active && u.verification_status !== "REJECTED",
      ),
    [usersQuery.data],
  );

  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return (usersQuery.data ?? []).filter((u) => {
      if (roleFilter && u.role !== roleFilter) return false;
      if (statusFilter === "ACTIVE" && !u.is_active) return false;
      if (statusFilter === "INACTIVE" && u.is_active) return false;
      if (verificationFilter && (u.verification_status ?? "") !== verificationFilter) {
        return false;
      }
      if (!q) return true;
      return (
        u.full_name.toLowerCase().includes(q) ||
        (u.phone_number ?? "").toLowerCase().includes(q) ||
        (u.email ?? "").toLowerCase().includes(q) ||
        (u.district ?? "").toLowerCase().includes(q)
      );
    });
  }, [usersQuery.data, userSearch, roleFilter, statusFilter, verificationFilter]);

  const handleConfirmUserStatus = async () => {
    if (!statusTarget) return;
    setUserActionError(null);
    const reason = statusReason.trim();
    if (reason.length < 3) {
      setUserActionError(
        t("admin.statusReasonRequired", "Please enter a reason (min 3 characters)."),
      );
      return;
    }
    try {
      const nextIsActive = statusTarget.action === "ACTIVATE";
      const approvalStatus =
        statusTarget.user.role === "OPERATOR"
          ? statusTarget.action === "REJECT_OPERATOR"
            ? "REJECTED"
            : statusTarget.action === "ACTIVATE"
              ? "APPROVED"
              : undefined
          : undefined;
      await updateUserStatus.mutateAsync({
        userId: statusTarget.user.id,
        payload: {
          is_active: nextIsActive,
          reason,
          ...(approvalStatus ? { approval_status: approvalStatus } : {}),
        },
      });
      setStatusTarget(null);
      setStatusReason("");
    } catch (err) {
      setUserActionError(err instanceof ApiError ? err.message : t("common.errorTitle"));
      setStatusTarget(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.users")} />
      <DemoControlPanel />
      {overviewQuery.isPending ? (
        <LoadingSkeleton rows={2} />
      ) : overviewQuery.isError ? (
        <ErrorState
          message={overviewQuery.error.message}
          onRetry={() => void overviewQuery.refetch()}
        />
      ) : ov ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label={t("admin.metricFarmers", "Registered Farmers")}
              value={ov.total_farmers_count ?? 0}
              icon={<Users className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricBuyers", "Buyers (Verified)")}
              value={`${ov.total_buyers_count ?? 0} (${ov.verified_buyers_count ?? 0})`}
              icon={<CheckCircle2 className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricOperators", "Active Operators")}
              value={ov.active_operators_count ?? 0}
              icon={<Users className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricListings", "Active Listings")}
              value={ov.active_listings_count ?? 0}
              icon={<Sprout className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricOpenAuctions", "Open Auctions")}
              value={ov.active_auctions_count}
              icon={<Gavel className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricPendingApprovals", "Pending Approvals")}
              value={ov.pending_allocation_approvals_count ?? 0}
              icon={<Activity className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricConfirmedOrders", "Confirmed / Pending Orders")}
              value={`${ov.confirmed_orders_count ?? 0} / ${ov.pending_confirmations_count}`}
              icon={<Package className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricCollectedProduce", "Collected Produce")}
              value={<QuantityDisplay grams={ov.total_collected_grams ?? 0} />}
              icon={<CheckCircle2 className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricFailedCollect", "Failed Collections")}
              value={ov.failed_collections_count}
              icon={<ShieldAlert className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricRecoveries", "Active Recoveries")}
              value={ov.recovery_events_count}
              icon={<Activity className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricEstRevenue", "Est. Committed Value")}
              value={<CurrencyDisplay paise={ov.estimated_farmer_revenue_paise ?? 0} />}
              icon={<Activity className="h-5 w-5" />}
            />
            <StatCard
              label={t("admin.metricReportedPayments", "Reported Payments")}
              value={<CurrencyDisplay paise={ov.reported_payments_paise ?? 0} />}
              icon={<CheckCircle2 className="h-5 w-5" />}
            />
          </div>

          <Card className="space-y-3">
            <h3 className="text-base font-bold text-brand-ink">
              {t("admin.workerHealthTitle", "Worker & External Integration Health")}
            </h3>
            <p className="text-xs text-brand-ink-muted">
              {t("admin.pendingJobsLabel", "Pending Jobs")}: {ov.pending_jobs_count} ·{" "}
              {t("admin.failedJobsLabel", "Failed Jobs")}: {ov.failed_jobs_count} ·{" "}
              {t("admin.unpublishedOutboxLabel", "Unpublished Outbox Events")}:{" "}
              {ov.unpublished_outbox_count} · {t("admin.openDisputesLabel", "Open Disputes")}:{" "}
              {ov.open_disputes_count}
            </p>
            <div className="grid gap-2 sm:grid-cols-3">
              {ov.integrations.map((item) => (
                <div
                  key={item.name}
                  className="rounded-lg border border-brand-border bg-brand-surface p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-brand-ink">{item.name}</span>
                    <Badge
                      className={
                        item.configured
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-brand-border bg-brand-background text-brand-ink-muted"
                      }
                    >
                      {item.mode}
                    </Badge>
                  </div>
                  <p className="mt-1 text-brand-ink-muted">{item.detail}</p>
                </div>
              ))}
            </div>
          </Card>
        </>
      ) : null}

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-bold text-brand-ink">
            {t("admin.usersAndVerificationTitle", "Users & Buyer Verification")} (
            {filteredUsers.length})
          </h3>
        </div>
        {userActionError ? <ErrorState message={userActionError} /> : null}

        {pendingOperators.length > 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            <span className="font-semibold">
              {t("admin.pendingOperatorsBanner", {
                count: pendingOperators.length,
                defaultValue: `${pendingOperators.length} operator registration(s) awaiting admin approval.`,
              })}
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setRoleFilter("OPERATOR");
                setStatusFilter("INACTIVE");
              }}
            >
              {t("admin.filterPendingOperatorsBtn", "Review Pending Operators")}
            </Button>
          </div>
        ) : null}

        <div className="grid gap-2 sm:grid-cols-4">
          <Input
            placeholder={t("admin.searchUsersPlaceholder", "Search name, phone, district...")}
            value={userSearch}
            onChange={(e) => setUserSearch(e.target.value)}
          />
          <Select
            ariaLabel={t("admin.filterRoleLabel", "Role")}
            value={roleFilter}
            onChange={setRoleFilter}
            options={[
              { value: "", label: t("admin.allRoles", "All Roles") },
              { value: "FARMER", label: t("roles.FARMER") },
              { value: "BUYER", label: t("roles.BUYER") },
              { value: "OPERATOR", label: t("roles.OPERATOR") },
              { value: "ADMIN", label: t("roles.ADMIN") },
            ]}
          />
          <Select
            ariaLabel={t("admin.filterStatusLabel", "Account Status")}
            value={statusFilter}
            onChange={setStatusFilter}
            options={[
              { value: "", label: t("admin.allAccountStatuses", "All Account Statuses") },
              { value: "ACTIVE", label: t("admin.activeOnly", "Active") },
              { value: "INACTIVE", label: t("admin.inactiveOnly", "Inactive") },
            ]}
          />
          <Select
            ariaLabel={t("admin.filterVerificationLabel", "Buyer Verification")}
            value={verificationFilter}
            onChange={setVerificationFilter}
            options={[
              { value: "", label: t("admin.allVerifications", "All Verification States") },
              { value: "VERIFIED", label: t("status.VERIFIED", "Verified") },
              { value: "PENDING", label: t("status.PENDING", "Pending") },
              { value: "REJECTED", label: t("status.REJECTED", "Rejected") },
            ]}
          />
        </div>

        {usersQuery.isPending ? (
          <LoadingSkeleton rows={3} />
        ) : (
          <DataTable<AdminUserSummary>
            columns={[
              { key: "name", header: t("admin.colName", "Name"), render: (u) => u.full_name },
              {
                key: "role",
                header: t("admin.colRole", "Role"),
                render: (u) => t(`roles.${u.role}`, u.role),
              },
              {
                key: "district",
                header: t("admin.colDistrict", "District"),
                render: (u) => u.district ?? "—",
              },
              {
                key: "status",
                header: t("admin.colStatus", "Status"),
                render: (u) => (
                  <StatusBadge
                    status={
                      u.is_active
                        ? "ACTIVE"
                        : u.role === "OPERATOR" && u.verification_status !== "REJECTED"
                          ? "PENDING"
                          : u.verification_status === "REJECTED"
                            ? "REJECTED"
                            : "CANCELLED"
                    }
                  />
                ),
              },
              {
                key: "verification",
                header: t("admin.colVerification", "Verification"),
                render: (u) => u.verification_status ?? "—",
              },
              {
                key: "action",
                header: t("admin.colActions", "Actions"),
                render: (u) => (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={updateUserStatus.isPending}
                      onClick={() => {
                        setUserActionError(null);
                        setStatusTarget({
                          user: u,
                          action: u.is_active ? "DEACTIVATE" : "ACTIVATE",
                        });
                      }}
                    >
                      {u.is_active
                        ? t("admin.deactivateBtn", "Deactivate")
                        : u.role === "OPERATOR"
                          ? t("admin.approveOperatorBtn", "Approve Operator")
                          : t("admin.activateBtn", "Activate")}
                    </Button>
                    {u.role === "OPERATOR" && !u.is_active && u.verification_status !== "REJECTED" ? (
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={updateUserStatus.isPending}
                        onClick={() => {
                          setUserActionError(null);
                          setStatusTarget({ user: u, action: "REJECT_OPERATOR" });
                        }}
                      >
                        {t("admin.rejectOperatorBtn", "Reject")}
                      </Button>
                    ) : null}
                    {u.role === "BUYER" && u.verification_status !== "VERIFIED" ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={verifyBuyer.isPending}
                        onClick={() =>
                          verifyBuyer.mutate({
                            buyerId: u.id,
                            payload: { verification_status: "VERIFIED", is_restricted: false },
                          })
                        }
                      >
                        {t("admin.verifyBuyerBtn", "Verify Buyer")}
                      </Button>
                    ) : null}
                  </div>
                ),
              },
            ]}
            rows={filteredUsers}
            getRowKey={(u) => u.id}
            emptyTitle={t("common.noRecords")}
          />
        )}
      </Card>

      <Card className="space-y-3">
        <h3 className="text-base font-bold text-brand-ink">
          {t("admin.operatorPermissionsTitle", "Operator Permissions")}
        </h3>
        <DataTable<OperatorPermissionSummary>
          columns={[
            { key: "op", header: t("admin.colOperator", "Operator"), render: (p) => p.operator_name },
            { key: "farmer", header: t("admin.colFarmer", "Farmer"), render: (p) => p.farmer_name },
            { key: "method", header: t("admin.colConsent", "Consent"), render: (p) => p.consent_method },
            {
              key: "status",
              header: t("admin.colStatus", "Status"),
              render: (p) => <StatusBadge status={p.is_active ? "ACTIVE" : "CANCELLED"} />,
            },
            {
              key: "action",
              header: t("admin.colActions", "Action"),
              render: (p) =>
                p.is_active ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => revokePerm.mutate(p.id)}
                  >
                    {t("admin.revokeBtn", "Revoke")}
                  </Button>
                ) : (
                  "—"
                ),
            },
          ]}
          rows={permsQuery.data ?? []}
          getRowKey={(p) => p.id}
          emptyTitle={t("common.noRecords")}
        />
      </Card>

      <Card className="space-y-3">
        <h3 className="text-base font-bold text-brand-ink">
          {t("admin.disputeReviewTitle", "Dispute Review")}
        </h3>
        <DataTable<DisputeCaseSummary>
          columns={[
            { key: "reason", header: t("admin.colReason", "Reason"), render: (d) => d.reason },
            { key: "status", header: t("admin.colStatus", "Status"), render: (d) => d.status },
            {
              key: "action",
              header: t("admin.colResolution", "Resolution"),
              render: (d) =>
                d.status !== "RESOLVED" ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      resolveDispute.mutate({
                        disputeId: d.id,
                        payload: {
                          status: "RESOLVED",
                          resolution_notes: "Reviewed and resolved by admin",
                        },
                      })
                    }
                  >
                    {t("admin.markResolvedBtn", "Mark Resolved")}
                  </Button>
                ) : (
                  d.resolution_notes ?? t("admin.resolvedLabel", "Resolved")
                ),
            },
          ]}
          rows={disputesQuery.data ?? []}
          getRowKey={(d) => d.id}
          emptyTitle={t("common.noRecords")}
        />
      </Card>

      <NotificationCenter />

      <ConfirmDialog
        open={statusTarget !== null}
        title={
          statusTarget?.action === "REJECT_OPERATOR"
            ? t("admin.confirmRejectOperatorTitle", "Reject Operator Registration")
            : statusTarget?.action === "DEACTIVATE"
              ? t("admin.confirmDeactivateTitle", "Deactivate User Account")
              : statusTarget?.user.role === "OPERATOR" && !statusTarget.user.is_active
                ? t("admin.confirmApproveOperatorTitle", "Approve Operator Account")
                : t("admin.confirmActivateTitle", "Activate User Account")
        }
        description={t(
          "admin.confirmStatusDesc",
          "Account status changes are audit-logged and immediately affect protected sessions.",
        )}
        destructive={
          statusTarget?.action === "DEACTIVATE" || statusTarget?.action === "REJECT_OPERATOR"
        }
        onConfirm={() => void handleConfirmUserStatus()}
        onCancel={() => {
          setStatusTarget(null);
          setStatusReason("");
        }}
      >
        <Input
          placeholder={t("admin.statusReasonPlaceholder", "Reason for status change (min 3 chars)")}
          value={statusReason}
          onChange={(e) => setStatusReason(e.target.value)}
        />
      </ConfirmDialog>
    </div>
  );
}

function AdminAuctionsView() {
  const { t, i18n } = useTranslation();
  const cropsQuery = useCropsQuery();
  const [search, setSearch] = useState("");
  const [cropCode, setCropCode] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<AdminAuctionSummary | null>(null);

  const query = useAdminAuctionsQuery({
    q: search.trim() || undefined,
    crop_code: cropCode || undefined,
    status_filter: statusFilter || undefined,
  });
  const rows = query.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.auctions")} />
      <Card className="grid gap-3 sm:grid-cols-3">
        <Input
          placeholder={t("admin.searchAuctionsPlaceholder", "Search farmer, crop, or auction...")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          value={cropCode}
          onChange={setCropCode}
          options={[
            { value: "", label: t("buyer.allCrops") },
            ...(cropsQuery.data ?? []).map((c) => ({
              value: c.code,
              label: c.name_en,
            })),
          ]}
        />
        <Select
          value={statusFilter}
          onChange={setStatusFilter}
          options={[
            { value: "", label: t("buyer.allStatuses") },
            { value: "OPEN", label: t("status.OPEN", "Open") },
            { value: "CLOSING", label: t("status.CLOSING", "Closing Soon") },
            { value: "CLOSED", label: t("status.CLOSED", "Closed") },
            { value: "SETTLED", label: t("status.SETTLED", "Settled") },
            { value: "CANCELLED", label: t("status.CANCELLED", "Cancelled") },
          ]}
        />
      </Card>

      {query.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : (
        <DataTable<AdminAuctionSummary>
          columns={[
            {
              key: "crop",
              header: t("admin.colCrop", "Crop"),
              render: (r) => getLocalizedCropName(r, i18n.language),
            },
            { key: "farmer", header: t("admin.colFarmer", "Farmer"), render: (r) => r.farmer_name },
            {
              key: "qty",
              header: t("admin.colQuantity", "Avail / Total"),
              render: (r) => (
                <span>
                  <QuantityDisplay grams={r.available_quantity_grams} /> /{" "}
                  <QuantityDisplay grams={r.total_quantity_grams} />
                </span>
              ),
            },
            {
              key: "reserve",
              header: t("admin.colReserve", "Reserve"),
              render: (r) => <CurrencyDisplay paise={r.min_bid_paise_per_kg} suffix="/ kg" />,
            },
            { key: "bids", header: t("admin.colBids", "Bids"), render: (r) => r.bids_count },
            { key: "status", header: t("admin.colStatus", "Status"), render: (r) => <StatusBadge status={r.status} /> },
            {
              key: "alloc",
              header: t("admin.colAllocation", "Allocation"),
              render: (r) => r.allocation_status,
            },
            {
              key: "ends",
              header: t("admin.colEndsAt", "Ends (IST)"),
              render: (r) => formatIstDateTime(r.ends_at, i18n.language),
            },
            {
              key: "detail",
              header: t("admin.colActions", "Details"),
              render: (r) => (
                <Button size="sm" variant="outline" onClick={() => setSelected(r)}>
                  {t("admin.inspectBtn", "Inspect")}
                </Button>
              ),
            },
          ]}
          rows={rows}
          getRowKey={(r) => r.id}
          emptyTitle={t("common.noRecords")}
        />
      )}

      {selected ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-lg space-y-3 rounded-xl border border-brand-border bg-white p-6 shadow-xl text-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-brand-ink">
                {getLocalizedCropName(selected, i18n.language)} — {selected.farmer_name}
              </h3>
              <Button size="sm" variant="outline" onClick={() => setSelected(null)}>
                {t("common.close")}
              </Button>
            </div>
            <p>{t("admin.colStatus", "Status")}: {selected.status} ({selected.allocation_status})</p>
            <p>{t("admin.colStartsAt", "Opened (IST)")}: {formatIstDateTime(selected.starts_at, i18n.language)}</p>
            <p>{t("admin.colEndsAt", "Ends (IST)")}: {formatIstDateTime(selected.ends_at, i18n.language)}</p>
            <p>{t("admin.colDeadline", "Collection Deadline (IST)")}: {formatIstDateTime(selected.collection_deadline_at, i18n.language)}</p>
            <p>{t("admin.colOrdersCount", "Linked Orders")}: {selected.order_ids.length}</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function AdminFailedCollectionsView() {
  const { t, i18n } = useTranslation();
  const [search, setSearch] = useState("");
  const [classification, setClassification] = useState("");
  const query = useAdminFailedCollectionsQuery({
    q: search.trim() || undefined,
    classification: classification || undefined,
  });

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.failedCollections")} />
      <Card className="grid gap-3 sm:grid-cols-2">
        <Input
          placeholder={t("admin.searchFailedPlaceholder", "Search farmer, buyer, crop...")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          value={classification}
          onChange={setClassification}
          options={[
            { value: "", label: t("admin.allClassifications", "All Classifications") },
            { value: "CANCELLED_BY_BUYER", label: t("status.CANCELLED_BY_BUYER", "Cancelled by buyer") },
            { value: "MISSED_COLLECTION", label: t("status.MISSED_COLLECTION", "Missed collection") },
            { value: "EXPIRED", label: t("status.EXPIRED", "Expired") },
            { value: "DISPUTED", label: t("status.DISPUTED", "Disputed") },
          ]}
        />
      </Card>

      {query.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : (
        <DataTable<AdminFailedCollectionSummary>
          columns={[
            {
              key: "crop",
              header: t("admin.colCrop", "Crop"),
              render: (r) => getLocalizedCropName(r, i18n.language),
            },
            { key: "farmer", header: t("admin.colFarmer", "Farmer"), render: (r) => r.farmer_name },
            { key: "buyer", header: t("admin.colBuyer", "Buyer"), render: (r) => r.buyer_name },
            {
              key: "qty",
              header: t("admin.colQuantity", "Affected Qty"),
              render: (r) => <QuantityDisplay grams={r.affected_quantity_grams} />,
            },
            {
              key: "cls",
              header: t("admin.colClassification", "Classification"),
              render: (r) => r.failure_classification,
            },
            {
              key: "reason",
              header: t("admin.colReason", "Reason"),
              render: (r) => r.failure_reason ?? "—",
            },
            {
              key: "rec",
              header: t("admin.colRecovery", "Recovery Status"),
              render: (r) => r.recovery_status,
            },
            {
              key: "time",
              header: t("admin.colTimeIst", "Updated (IST)"),
              render: (r) => formatIstDateTime(r.failure_timestamp, i18n.language),
            },
          ]}
          rows={query.data ?? []}
          getRowKey={(r) => r.order_id}
          emptyTitle={t("common.noRecords")}
        />
      )}
    </div>
  );
}

function AdminRecoveryView() {
  const { t, i18n } = useTranslation();
  const query = useAdminRecoveriesQuery();

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.recovery")} />
      {query.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : (
        <DataTable<AdminRecoverySummary>
          columns={[
            {
              key: "crop",
              header: t("admin.colCrop", "Crop"),
              render: (r) => getLocalizedCropName(r, i18n.language),
            },
            { key: "farmer", header: t("admin.colFarmer", "Farmer"), render: (r) => r.farmer_name },
            {
              key: "affected",
              header: t("admin.colAffectedQty", "Affected"),
              render: (r) => <QuantityDisplay grams={r.affected_quantity_grams} />,
            },
            {
              key: "recovered",
              header: t("admin.colRecoveredQty", "Recovered"),
              render: (r) => <QuantityDisplay grams={r.recovered_quantity_grams} />,
            },
            {
              key: "standby",
              header: t("admin.colStandby", "Standby Buyers"),
              render: (r) => r.standby_buyers_count,
            },
            {
              key: "approval",
              header: t("admin.colApproval", "Approval / Confirm"),
              render: (r) => `${r.farmer_approval_status} / ${r.buyer_confirmation_status}`,
            },
            {
              key: "outcome",
              header: t("admin.colOutcome", "Outcome"),
              render: (r) => <StatusBadge status={r.final_outcome} />,
            },
            {
              key: "deadline",
              header: t("admin.colDeadline", "Deadline (IST)"),
              render: (r) => formatIstDateTime(r.remaining_collection_deadline_at, i18n.language),
            },
          ]}
          rows={query.data ?? []}
          getRowKey={(r) => r.original_order_id}
          emptyTitle={t("common.noRecords")}
        />
      )}
    </div>
  );
}

function AdminAuditView() {
  const { t, i18n } = useTranslation();
  const [search, setSearch] = useState("");
  const auditQuery = useAdminAuditEventsQuery(undefined, search.trim() || undefined);

  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.audit")} />
      <Card>
        <Input
          className="max-w-sm"
          placeholder={t("admin.searchAuditPlaceholder", "Search actor, action, farmer, resource...")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </Card>
      {auditQuery.isPending ? (
        <LoadingSkeleton rows={4} />
      ) : auditQuery.isError ? (
        <ErrorState message={auditQuery.error.message} onRetry={() => void auditQuery.refetch()} />
      ) : (
        <DataTable<AuditEventSummary>
          columns={[
            { key: "action", header: t("admin.colAction", "Action"), render: (e) => e.action },
            {
              key: "actor",
              header: t("admin.colActor", "Actor"),
              render: (e) =>
                e.actor_name
                  ? `${e.actor_name} (${e.actor_role ?? ""})`
                  : e.actor_user_id?.slice(0, 8) ?? "system",
            },
            {
              key: "farmer",
              header: t("admin.colFarmer", "Farmer"),
              render: (e) => e.farmer_name ?? "—",
            },
            {
              key: "resource",
              header: t("admin.colResource", "Resource"),
              render: (e) => `${e.resource_type} (${e.resource_id ?? "—"})`,
            },
            {
              key: "time",
              header: t("admin.colTimeIst", "Time (IST)"),
              render: (e) => formatIstDateTime(e.created_at, i18n.language),
            },
          ]}
          rows={auditQuery.data ?? []}
          getRowKey={(e) => e.id}
          emptyTitle={t("common.noRecords")}
        />
      )}
    </div>
  );
}

function AdminAnalyticsPage() {
  const { t } = useTranslation();
  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.admin.analytics")} />
      <ImpactAnalyticsView />
    </div>
  );
}

export function AdminDashboard() {
  return (
    <Routes>
      <Route index element={<AdminOperationsView />} />
      <Route path="auctions" element={<AdminAuctionsView />} />
      <Route path="failed-collections" element={<AdminFailedCollectionsView />} />
      <Route path="recovery" element={<AdminRecoveryView />} />
      <Route path="crops" element={<AdminCropsView />} />
      <Route path="analytics" element={<AdminAnalyticsPage />} />
      <Route path="audit" element={<AdminAuditView />} />
      <Route path="system" element={<SystemStatusPage />} />
    </Routes>
  );
}
