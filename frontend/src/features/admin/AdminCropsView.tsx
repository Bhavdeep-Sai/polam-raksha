import { useState } from "react";
import { useTranslation } from "react-i18next";

import { DataTable } from "@/components/common/DataTable";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  useAdminCropsQuery,
  useCreateCropMutation,
  useUpdateCropMutation,
} from "@/hooks/queries";
import { ApiError, type CropCatalogItem } from "@/services/api";

export function AdminCropsView() {
  const { t } = useTranslation();
  const cropsQuery = useAdminCropsQuery();
  const createMutation = useCreateCropMutation();
  const updateMutation = useUpdateCropMutation();

  const [search, setSearch] = useState("");
  const [code, setCode] = useState("");
  const [nameEn, setNameEn] = useState("");
  const [nameTe, setNameTe] = useState("");
  const [nameHi, setNameHi] = useState("");
  const [nameTa, setNameTa] = useState("");
  const [shelfLifeHours, setShelfLifeHours] = useState("48");
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  const [editingCrop, setEditingCrop] = useState<CropCatalogItem | null>(null);
  const [editNameEn, setEditNameEn] = useState("");
  const [editNameTe, setEditNameTe] = useState("");
  const [editNameHi, setEditNameHi] = useState("");
  const [editNameTa, setEditNameTa] = useState("");
  const [editShelfLife, setEditShelfLife] = useState("48");

  const crops = (cropsQuery.data ?? []).filter((c) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      c.code.toLowerCase().includes(q) ||
      c.name_en.toLowerCase().includes(q) ||
      c.name_te.toLowerCase().includes(q) ||
      (c.name_hi ?? "").toLowerCase().includes(q) ||
      (c.name_ta ?? "").toLowerCase().includes(q)
    );
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setFormSuccess(null);
    try {
      await createMutation.mutateAsync({
        code: code.trim().toUpperCase(),
        name_en: nameEn.trim(),
        name_te: nameTe.trim(),
        name_hi: nameHi.trim() || null,
        name_ta: nameTa.trim() || null,
        default_shelf_life_hours: Number(shelfLifeHours) || 48,
      });
      setCode("");
      setNameEn("");
      setNameTe("");
      setNameHi("");
      setNameTa("");
      setShelfLifeHours("48");
      setFormSuccess(t("admin.cropCreatedSuccess", "Crop added to catalog."));
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  const openEdit = (crop: CropCatalogItem) => {
    setEditingCrop(crop);
    setEditNameEn(crop.name_en);
    setEditNameTe(crop.name_te);
    setEditNameHi(crop.name_hi ?? "");
    setEditNameTa(crop.name_ta ?? "");
    setEditShelfLife(String(crop.default_shelf_life_hours));
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCrop) return;
    setFormError(null);
    try {
      await updateMutation.mutateAsync({
        cropId: editingCrop.id,
        payload: {
          name_en: editNameEn.trim(),
          name_te: editNameTe.trim(),
          name_hi: editNameHi.trim() || null,
          name_ta: editNameTa.trim() || null,
          default_shelf_life_hours: Number(editShelfLife) || 48,
        },
      });
      setEditingCrop(null);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.admin.crops", "Crop Catalogue")}
        description={t(
          "admin.ivrCropPreservedNote",
          "Static IVR keypad mappings (1 Tomato, 2 Onion, 3 Brinjal) remain fixed for reliability.",
        )}
      />

      <Card className="space-y-4">
        <h3 className="text-base font-bold text-brand-ink">
          {t("admin.addCropTitle", "Add New Crop")}
        </h3>
        {formError ? <ErrorState message={formError} /> : null}
        {formSuccess ? (
          <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
            {formSuccess}
          </div>
        ) : null}

        <form onSubmit={(e) => void handleCreate(e)} className="grid gap-3 sm:grid-cols-3">
          <Input
            placeholder={t("admin.cropCodePlaceholder", "Code (e.g., MANGO)")}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <Input
            placeholder={t("admin.cropNameEnPlaceholder", "English Name")}
            value={nameEn}
            onChange={(e) => setNameEn(e.target.value)}
            required
          />
          <Input
            placeholder={t("admin.cropNameTePlaceholder", "Telugu Name (తెలుగు)")}
            value={nameTe}
            onChange={(e) => setNameTe(e.target.value)}
            required
          />
          <Input
            placeholder={t("admin.cropNameHiPlaceholder", "Hindi Name (हिन्दी)")}
            value={nameHi}
            onChange={(e) => setNameHi(e.target.value)}
          />
          <Input
            placeholder={t("admin.cropNameTaPlaceholder", "Tamil Name (தமிழ்)")}
            value={nameTa}
            onChange={(e) => setNameTa(e.target.value)}
          />
          <Input
            type="number"
            min="1"
            max="720"
            placeholder={t("admin.shelfLifePlaceholder", "Shelf life (hours)")}
            value={shelfLifeHours}
            onChange={(e) => setShelfLifeHours(e.target.value)}
            required
          />
          <div className="sm:col-span-3">
            <Button type="submit" disabled={createMutation.isPending}>
              {t("admin.addCropBtn", "Add Crop")}
            </Button>
          </div>
        </form>
      </Card>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-bold text-brand-ink">
            {t("admin.cropListTitle", "Registered Crops")} ({crops.length})
          </h3>
          <Input
            className="max-w-xs"
            placeholder={t("admin.searchCropsPlaceholder", "Search crops...")}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {cropsQuery.isPending ? (
          <LoadingSkeleton rows={3} />
        ) : cropsQuery.isError ? (
          <ErrorState
            message={cropsQuery.error.message}
            onRetry={() => void cropsQuery.refetch()}
          />
        ) : (
          <DataTable<CropCatalogItem>
            columns={[
              { key: "code", header: t("admin.colCode", "Code"), render: (c) => c.code },
              {
                key: "names",
                header: t("admin.colNames", "Multilingual Names"),
                render: (c) =>
                  `${c.name_en} / ${c.name_te}${c.name_hi ? ` / ${c.name_hi}` : ""}${c.name_ta ? ` / ${c.name_ta}` : ""}`,
              },
              {
                key: "shelf",
                header: t("admin.colShelfLife", "Shelf Life"),
                render: (c) => `${c.default_shelf_life_hours}h`,
              },
              {
                key: "status",
                header: t("admin.colStatus", "Status"),
                render: (c) => (
                  <StatusBadge status={c.is_active === false ? "CANCELLED" : "ACTIVE"} />
                ),
              },
              {
                key: "actions",
                header: t("admin.colActions", "Actions"),
                render: (c) => (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => openEdit(c)}>
                      {t("admin.editBtn", "Edit")}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={updateMutation.isPending}
                      onClick={() =>
                        updateMutation.mutate({
                          cropId: c.id,
                          payload: { is_active: c.is_active === false },
                        })
                      }
                    >
                      {c.is_active === false
                        ? t("admin.activateBtn", "Activate")
                        : t("admin.deactivateBtn", "Deactivate")}
                    </Button>
                  </div>
                ),
              },
            ]}
            rows={crops}
            getRowKey={(c) => c.id}
            emptyTitle={t("common.noRecords")}
          />
        )}
      </Card>

      {editingCrop ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl border border-brand-border bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-brand-ink">
              {t("admin.editCropTitle", "Edit Crop")} ({editingCrop.code})
            </h3>
            <form onSubmit={(e) => void handleSaveEdit(e)} className="space-y-3">
              <Input
                value={editNameEn}
                onChange={(e) => setEditNameEn(e.target.value)}
                placeholder="English"
                required
              />
              <Input
                value={editNameTe}
                onChange={(e) => setEditNameTe(e.target.value)}
                placeholder="Telugu"
                required
              />
              <Input
                value={editNameHi}
                onChange={(e) => setEditNameHi(e.target.value)}
                placeholder="Hindi"
              />
              <Input
                value={editNameTa}
                onChange={(e) => setEditNameTa(e.target.value)}
                placeholder="Tamil"
              />
              <Input
                type="number"
                min="1"
                max="720"
                value={editShelfLife}
                onChange={(e) => setEditShelfLife(e.target.value)}
                required
              />
              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setEditingCrop(null)}
                >
                  {t("common.cancel")}
                </Button>
                <Button type="submit" disabled={updateMutation.isPending}>
                  {t("common.confirm")}
                </Button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
