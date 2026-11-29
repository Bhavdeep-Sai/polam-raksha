import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";

import { AccessibleFormField } from "@/components/common/AccessibleFormField";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useRegisterMutation } from "@/hooks/queries";
import { apiClient, ApiError } from "@/services/api";

const registerSchema = z.object({
  full_name: z.string().min(2, "Enter your full name"),
  role: z.enum(["FARMER", "BUYER"]),
  phone_number: z.string().min(10, "Enter a valid phone number").max(20),
  otp: z.string().regex(/^\d{6}$/, "Enter the 6-digit OTP"),
  pin: z.string().regex(/^\d{4,6}$/, "PIN must be 4 to 6 digits"),
  village: z.string().optional(),
  mandal: z.string().optional(),
  district: z.string().optional(),
  exact_pickup_address: z.string().optional(),
  business_name: z.string().optional(),
});

type RegisterValues = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const { t, i18n } = useTranslation();
  const [searchParams] = useSearchParams();
  const initialRole = searchParams.get("role") === "BUYER" ? "BUYER" : "FARMER";
  const registerMutation = useRegisterMutation();
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [otpPreview, setOtpPreview] = useState<string | null>(null);
  const [otpSending, setOtpSending] = useState(false);

  const {
    register,
    watch,
    setValue,
    getValues,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      role: initialRole,
    },
  });

  const selectedRole = watch("role");

  const handleRequestOtp = async () => {
    setErrorMsg(null);
    const phone = getValues("phone_number");
    if (!phone || phone.length < 10) {
      setErrorMsg(t("auth.enterPhoneFirst"));
      return;
    }
    setOtpSending(true);
    try {
      const res = await apiClient.requestOtp({
        phone_number: phone,
        purpose: "REGISTER",
      });
      setOtpPreview(res.dev_otp_preview ?? null);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    } finally {
      setOtpSending(false);
    }
  };

  const onSubmit = async (values: RegisterValues) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    const prefLang = i18n.language.startsWith("te")
      ? "te"
      : i18n.language.startsWith("hi")
        ? "hi"
        : i18n.language.startsWith("ta")
          ? "ta"
          : "en";
    try {
      await registerMutation.mutateAsync({
        full_name: values.full_name,
        role: values.role,
        phone_number: values.phone_number,
        otp: values.otp,
        pin: values.pin,
        preferred_language: prefLang,
        village: values.village || null,
        mandal: values.mandal || null,
        district: values.district || null,
        exact_pickup_address: values.exact_pickup_address || null,
        business_name: values.business_name || null,
        buyer_type: values.role === "BUYER" ? "wholesaler" : null,
      });
      setSuccessMsg(t("auth.registerSuccess"));
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader
        title={t("auth.registerTitle")}
        description={t("auth.registerSubtitle")}
      />

      {errorMsg ? (
        <div className="mb-4">
          <ErrorState message={errorMsg} />
        </div>
      ) : null}

      {successMsg ? (
        <Card className="mb-4 border-green-800/40 bg-green-50 text-green-950">
          <p className="font-semibold">{successMsg}</p>
          <Link
            to="/login"
            className="mt-2 inline-block font-bold text-brand-primary underline"
          >
            {t("nav.login")}
          </Link>
        </Card>
      ) : null}

      <Card>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <AccessibleFormField
            id="reg-role"
            label={t("auth.roleLabel")}
            error={errors.role?.message}
            required
          >
            <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t("auth.roleLabel")}>
              {(["FARMER", "BUYER"] as const).map((roleOption) => {
                const active = selectedRole === roleOption;
                return (
                  <button
                    key={roleOption}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => setValue("role", roleOption, { shouldValidate: true })}
                    className={
                      active
                        ? "min-h-11 rounded-lg border-2 border-brand-primary bg-brand-primary px-4 py-2 text-sm font-bold text-white shadow-xs transition-colors"
                        : "min-h-11 rounded-lg border-2 border-brand-border bg-white px-4 py-2 text-sm font-semibold text-brand-ink hover:border-brand-primary/60 hover:bg-brand-surface transition-colors"
                    }
                  >
                    {t(`roles.${roleOption}`)}
                  </button>
                );
              })}
            </div>
          </AccessibleFormField>

          <AccessibleFormField
            id="reg-name"
            label={t("auth.fullNameLabel")}
            error={errors.full_name?.message}
            required
          >
            <Input id="reg-name" {...register("full_name")} />
          </AccessibleFormField>

          <AccessibleFormField
            id="reg-phone"
            label={t("auth.phoneLabel")}
            error={errors.phone_number?.message}
            required
          >
            <div className="flex items-center gap-2">
              <Input
                id="reg-phone"
                type="tel"
                placeholder="+919000000001"
                className="min-w-0 flex-1"
                {...register("phone_number")}
              />
              <Button
                type="button"
                variant="outline"
                disabled={otpSending}
                className="shrink-0 whitespace-nowrap"
                onClick={() => void handleRequestOtp()}
              >
                {otpSending ? t("auth.sendingOtp") : t("auth.sendOtp")}
              </Button>
            </div>
          </AccessibleFormField>

          {otpPreview ? (
            <div
              role="status"
              className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-950"
            >
              {t("auth.devOtpPreview")}: <span className="font-mono text-sm">{otpPreview}</span>
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <AccessibleFormField
              id="reg-otp"
              label={t("auth.otpLabel")}
              error={errors.otp?.message}
              required
            >
              <Input
                id="reg-otp"
                inputMode="numeric"
                maxLength={6}
                placeholder="123456"
                {...register("otp")}
              />
            </AccessibleFormField>

            <AccessibleFormField
              id="reg-pin"
              label={t("auth.pinLoginInputLabel")}
              error={errors.pin?.message}
              required
            >
              <Input
                id="reg-pin"
                type="password"
                inputMode="numeric"
                maxLength={6}
                placeholder={t("auth.pinPlaceholder")}
                {...register("pin")}
              />
            </AccessibleFormField>
          </div>

          {selectedRole === "FARMER" ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <AccessibleFormField id="reg-village" label={t("auth.villageLabel")}>
                <Input id="reg-village" {...register("village")} />
              </AccessibleFormField>
              <AccessibleFormField id="reg-mandal" label={t("auth.mandalLabel")}>
                <Input id="reg-mandal" {...register("mandal")} />
              </AccessibleFormField>
              <AccessibleFormField id="reg-district" label={t("auth.districtLabel")}>
                <Input id="reg-district" {...register("district")} />
              </AccessibleFormField>
              <AccessibleFormField id="reg-address" label={t("auth.addressLabel")}>
                <Input id="reg-address" {...register("exact_pickup_address")} />
              </AccessibleFormField>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <AccessibleFormField id="reg-biz" label={t("auth.businessNameLabel")}>
                <Input id="reg-biz" {...register("business_name")} />
              </AccessibleFormField>
              <AccessibleFormField id="reg-buyer-district" label={t("auth.districtLabel")}>
                <Input id="reg-buyer-district" {...register("district")} />
              </AccessibleFormField>
            </div>
          )}

          <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
            {t("auth.createAccountButton")}
          </Button>
        </form>
      </Card>
    </div>
  );
}
