import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  useMyBuyerProfileQuery,
  useMyFarmerProfileQuery,
  useUpdateMyBuyerProfileMutation,
  useUpdateMyFarmerProfileMutation,
} from "@/hooks/queries";
import { ApiError } from "@/services/api";

export function FarmerProfileView() {
  const { t, i18n } = useTranslation();
  const profileQuery = useMyFarmerProfileQuery();
  const updateMutation = useUpdateMyFarmerProfileMutation();
  const [isEditing, setIsEditing] = useState(false);
  const [fullName, setFullName] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<"te" | "en" | "hi" | "ta">("te");
  const [village, setVillage] = useState("");
  const [mandal, setMandal] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("");
  const [exactPickupAddress, setExactPickupAddress] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const profile = profileQuery.data;

  const startEdit = () => {
    if (!profile) return;
    setFullName(profile.full_name);
    setPreferredLanguage((profile.preferred_language as "te" | "en" | "hi" | "ta") || "te");
    setVillage(profile.village);
    setMandal(profile.mandal);
    setDistrict(profile.district);
    setStateName(profile.state);
    setExactPickupAddress(profile.exact_pickup_address);
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsEditing(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await updateMutation.mutateAsync({
        full_name: fullName.trim(),
        preferred_language: preferredLanguage,
        village: village.trim(),
        mandal: mandal.trim(),
        district: district.trim(),
        state: stateName.trim(),
        exact_pickup_address: exactPickupAddress.trim(),
      });
      void i18n.changeLanguage(updated.preferred_language);
      setIsEditing(false);
      setSuccessMsg(t("profile.savedSuccess", "Profile updated successfully."));
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.profile", "My Profile")}
        description={t(
          "profile.farmerSubtitle",
          "Manage your contact details and default farm pickup address. Location changes do not alter already confirmed orders.",
        )}
      />

      {profileQuery.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : profileQuery.isError ? (
        <ErrorState
          message={profileQuery.error.message}
          onRetry={() => void profileQuery.refetch()}
        />
      ) : profile ? (
        <Card className="space-y-4">
          {errorMsg ? <ErrorState message={errorMsg} /> : null}
          {successMsg ? (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
              {successMsg}
            </div>
          ) : null}

          {!isEditing ? (
            <div className="space-y-4">
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.fullNameLabel", "Full Name")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.full_name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.phoneReadOnlyLabel", "Registered Phone (Read-Only)")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.phone_number ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.languageLabel", "Preferred Language")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.preferred_language.toUpperCase()}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.locationLabel", "Village / Mandal / District")}</dt>
                  <dd className="font-semibold text-brand-ink">
                    {profile.village}, {profile.mandal}, {profile.district}, {profile.state}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-xs text-brand-ink-muted">{t("profile.pickupAddressLabel", "Farm Pickup Address")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.exact_pickup_address}</dd>
                </div>
              </dl>
              <Button type="button" onClick={startEdit}>
                {t("profile.editBtn", "Edit Profile")}
              </Button>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSave(e)} className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.fullNameLabel", "Full Name")}</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.languageLabel", "Preferred Language")}</label>
                <select
                  className="h-10 w-full rounded-lg border border-brand-border bg-white px-3 text-sm"
                  value={preferredLanguage}
                  onChange={(e) =>
                    setPreferredLanguage(e.target.value as "te" | "en" | "hi" | "ta")
                  }
                >
                  <option value="te">తెలుగు (te)</option>
                  <option value="en">English (en)</option>
                  <option value="hi">हिन्दी (hi)</option>
                  <option value="ta">தமிழ் (ta)</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.villageLabel", "Village")}</label>
                <Input value={village} onChange={(e) => setVillage(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.mandalLabel", "Mandal")}</label>
                <Input value={mandal} onChange={(e) => setMandal(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.districtLabel", "District")}</label>
                <Input value={district} onChange={(e) => setDistrict(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.stateLabel", "State")}</label>
                <Input value={stateName} onChange={(e) => setStateName(e.target.value)} required />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.pickupAddressLabel", "Farm Pickup Address")}</label>
                <Input
                  value={exactPickupAddress}
                  onChange={(e) => setExactPickupAddress(e.target.value)}
                  required
                />
              </div>
              <div className="flex gap-2 sm:col-span-2">
                <Button type="submit" disabled={updateMutation.isPending}>
                  {t("profile.saveBtn", "Save Changes")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setIsEditing(false)}
                >
                  {t("common.cancel")}
                </Button>
              </div>
            </form>
          )}
        </Card>
      ) : null}
    </div>
  );
}

export function BuyerProfileView() {
  const { t, i18n } = useTranslation();
  const profileQuery = useMyBuyerProfileQuery();
  const updateMutation = useUpdateMyBuyerProfileMutation();
  const [isEditing, setIsEditing] = useState(false);
  const [fullName, setFullName] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<"te" | "en" | "hi" | "ta">("en");
  const [businessName, setBusinessName] = useState("");
  const [buyerType, setBuyerType] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("");
  const [gstin, setGstin] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const profile = profileQuery.data;

  const startEdit = () => {
    if (!profile) return;
    setFullName(profile.full_name);
    setPreferredLanguage((profile.preferred_language as "te" | "en" | "hi" | "ta") || "en");
    setBusinessName(profile.business_name);
    setBuyerType(profile.buyer_type);
    setDistrict(profile.district);
    setStateName(profile.state);
    setGstin(profile.gstin ?? "");
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsEditing(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await updateMutation.mutateAsync({
        full_name: fullName.trim(),
        preferred_language: preferredLanguage,
        business_name: businessName.trim(),
        buyer_type: buyerType.trim(),
        district: district.trim(),
        state: stateName.trim(),
        gstin: gstin.trim() || null,
      });
      void i18n.changeLanguage(updated.preferred_language);
      setIsEditing(false);
      setSuccessMsg(t("profile.savedSuccess", "Profile updated successfully."));
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.profile", "My Profile")}
        description={t(
          "profile.buyerSubtitle",
          "Manage your business details. Changing a verified business name or GSTIN triggers verification review.",
        )}
      />

      {profileQuery.isPending ? (
        <LoadingSkeleton rows={3} />
      ) : profileQuery.isError ? (
        <ErrorState
          message={profileQuery.error.message}
          onRetry={() => void profileQuery.refetch()}
        />
      ) : profile ? (
        <Card className="space-y-4">
          {errorMsg ? <ErrorState message={errorMsg} /> : null}
          {successMsg ? (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-900">
              {successMsg}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <StatusBadge status={profile.verification_status} />
            <StatusBadge status={profile.is_active ? "ACTIVE" : "CANCELLED"} />
            <span className="rounded-md border border-brand-border bg-brand-bg px-2 py-1 font-semibold text-brand-ink">
              {t("nav.buyer.reliability")}: {profile.reliability_score} / 100
            </span>
          </div>

          {!isEditing ? (
            <div className="space-y-4">
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.fullNameLabel", "Full Name")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.full_name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.phoneReadOnlyLabel", "Registered Phone (Read-Only)")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.phone_number ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.businessNameLabel", "Business Name")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.business_name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.buyerTypeLabel", "Buyer Category")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.buyer_type}</dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.districtLabel", "District")}</dt>
                  <dd className="font-semibold text-brand-ink">
                    {profile.district}, {profile.state}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-brand-ink-muted">{t("profile.gstinLabel", "GSTIN (Optional)")}</dt>
                  <dd className="font-semibold text-brand-ink">{profile.gstin ?? "—"}</dd>
                </div>
              </dl>
              <Button type="button" onClick={startEdit}>
                {t("profile.editBtn", "Edit Profile")}
              </Button>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSave(e)} className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.fullNameLabel", "Full Name")}</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.languageLabel", "Preferred Language")}</label>
                <select
                  className="h-10 w-full rounded-lg border border-brand-border bg-white px-3 text-sm"
                  value={preferredLanguage}
                  onChange={(e) =>
                    setPreferredLanguage(e.target.value as "te" | "en" | "hi" | "ta")
                  }
                >
                  <option value="en">English (en)</option>
                  <option value="te">తెలుగు (te)</option>
                  <option value="hi">हिन्दी (hi)</option>
                  <option value="ta">தமிழ் (ta)</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.businessNameLabel", "Business Name")}</label>
                <Input value={businessName} onChange={(e) => setBusinessName(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.buyerTypeLabel", "Buyer Category")}</label>
                <Input value={buyerType} onChange={(e) => setBuyerType(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.districtLabel", "District")}</label>
                <Input value={district} onChange={(e) => setDistrict(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.stateLabel", "State")}</label>
                <Input value={stateName} onChange={(e) => setStateName(e.target.value)} required />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs font-semibold text-brand-ink">{t("profile.gstinLabel", "GSTIN (Optional)")}</label>
                <Input value={gstin} onChange={(e) => setGstin(e.target.value)} />
              </div>
              <div className="flex gap-2 sm:col-span-2">
                <Button type="submit" disabled={updateMutation.isPending}>
                  {t("profile.saveBtn", "Save Changes")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setIsEditing(false)}
                >
                  {t("common.cancel")}
                </Button>
              </div>
            </form>
          )}
        </Card>
      ) : null}
    </div>
  );
}
