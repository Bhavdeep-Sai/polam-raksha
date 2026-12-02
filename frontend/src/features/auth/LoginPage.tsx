import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";

import { AccessibleFormField } from "@/components/common/AccessibleFormField";
import { ErrorState } from "@/components/common/ErrorState";
import { OtpInput } from "@/components/common/OtpInput";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { getDefaultRouteForRole, useAuth } from "@/features/auth/AuthContext";
import { apiClient, ApiError } from "@/services/api";

const pinSchema = z.object({
  phone_number: z.string().min(10, "Enter a valid phone number").max(20),
  pin: z.string().regex(/^\d{4,6}$/, "PIN must be 4 to 6 digits"),
});

const verifyOtpSchema = z.object({
  phone_number: z.string().min(10, "Enter a valid phone number").max(20),
  otp: z.string().regex(/^\d{6}$/, "OTP must be 6 digits"),
});

type PinValues = z.infer<typeof pinSchema>;
type VerifyOtpValues = z.infer<typeof verifyOtpSchema>;

export function LoginPage() {
  const { t } = useTranslation();
  const { loginWithPin } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"pin" | "verify_otp">("pin");
  const [apiError, setApiError] = useState<string | null>(null);
  const [otpPreview, setOtpPreview] = useState<string | null>(null);
  const [isDemoOtpMode, setIsDemoOtpMode] = useState(false);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [otpSending, setOtpSending] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  useEffect(() => {
    if (cooldownSeconds <= 0) return;
    const timer = window.setTimeout(() => {
      setCooldownSeconds((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [cooldownSeconds]);

  const pinForm = useForm<PinValues>({
    resolver: zodResolver(pinSchema),
  });

  const otpForm = useForm<VerifyOtpValues>({
    resolver: zodResolver(verifyOtpSchema),
  });

  const handlePinSubmit = async (values: PinValues) => {
    setApiError(null);
    try {
      const user = await loginWithPin(values);
      navigate(getDefaultRouteForRole(user.role));
    } catch (err) {
      setApiError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  const handleRequestVerifyOtp = async () => {
    setApiError(null);
    setVerifyMessage(null);
    setOtpPreview(null);
    setIsDemoOtpMode(false);
    const phone = otpForm.getValues("phone_number");
    if (!phone || phone.length < 10) {
      setApiError(t("auth.enterPhoneFirst"));
      return;
    }
    setOtpSending(true);
    try {
      const res = await apiClient.requestOtp({
        phone_number: phone,
        purpose: "VERIFY_PHONE",
      });
      const demoCode = res.is_demo_mode
        ? (res.demo_otp_preview ?? null)
        : (res.dev_otp_preview ?? null);
      setIsDemoOtpMode(Boolean(res.is_demo_mode));
      setOtpPreview(demoCode);
      setVerifyMessage(
        res.is_demo_mode
          ? t("auth.demoOtpModeNote", "Demo OTP Mode active")
          : res.auth_mode === "real_sms"
            ? t("auth.otpSentSms", "OTP sent via SMS to your mobile number.")
            : t("auth.otpSent"),
      );
      setCooldownSeconds(res.cooldown_seconds ?? 60);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : t("common.errorTitle");
      setApiError(msg);
      const match = msg.match(/(\d+)s/);
      if (match?.[1]) {
        setCooldownSeconds(Number(match[1]));
      }
    } finally {
      setOtpSending(false);
    }
  };

  const handleVerifyOtpSubmit = async (values: VerifyOtpValues) => {
    setApiError(null);
    setVerifyMessage(null);
    try {
      const res = await apiClient.verifyOtp({
        phone_number: values.phone_number,
        otp: values.otp,
        purpose: "VERIFY_PHONE",
      });
      if (res.verified) {
        setVerifyMessage(t("auth.phoneVerifiedSuccess"));
      }
    } catch (err) {
      setApiError(err instanceof ApiError ? err.message : t("common.errorTitle"));
    }
  };

  return (
    <div className="mx-auto max-w-lg">
      <PageHeader
        title={t("auth.loginTitle")}
        description={t("auth.loginSubtitle")}
      />

      <div className="mb-4 flex gap-2" role="tablist" aria-label={t("auth.loginTitle")}>
        <Button
          role="tab"
          aria-selected={mode === "pin"}
          variant={mode === "pin" ? "default" : "outline"}
          onClick={() => {
            setMode("pin");
            setApiError(null);
          }}
        >
          {t("auth.pinTab")}
        </Button>
        <Button
          role="tab"
          aria-selected={mode === "verify_otp"}
          variant={mode === "verify_otp" ? "default" : "outline"}
          onClick={() => {
            setMode("verify_otp");
            setApiError(null);
          }}
        >
          {t("auth.verifyPhoneTab")}
        </Button>
      </div>

      {apiError ? (
        <div className="mb-4">
          <ErrorState message={apiError} />
        </div>
      ) : null}

      {verifyMessage ? (
        <Card className="mb-4 border-green-800/30 bg-green-50 text-sm font-semibold text-green-950">
          {verifyMessage}
          {otpPreview ? (
            <span className="ml-2 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 font-mono text-xs text-amber-950">
              {isDemoOtpMode
                ? t("auth.demoOtpModeBadge", "Demo OTP Mode")
                : t("auth.devOtpPreview")}
              : {otpPreview}
            </span>
          ) : null}
        </Card>
      ) : null}

      <Card>
        {mode === "pin" ? (
          <form onSubmit={pinForm.handleSubmit(handlePinSubmit)} className="space-y-4">
            <AccessibleFormField
              id="pin-phone"
              label={t("auth.phoneLabel")}
              error={pinForm.formState.errors.phone_number?.message}
              required
            >
              <Input
                id="pin-phone"
                type="tel"
                placeholder="+919000000001"
                autoComplete="tel"
                {...pinForm.register("phone_number")}
              />
            </AccessibleFormField>

            <AccessibleFormField
              id="pin-code"
              label={t("auth.pinLabel")}
              error={pinForm.formState.errors.pin?.message}
              required
            >
              <Input
                id="pin-code"
                type="password"
                inputMode="numeric"
                maxLength={6}
                placeholder={t("auth.pinPlaceholder")}
                autoComplete="one-time-code"
                {...pinForm.register("pin")}
              />
            </AccessibleFormField>

            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={pinForm.formState.isSubmitting}
            >
              {t("auth.signInButton")}
            </Button>
          </form>
        ) : (
          <form onSubmit={otpForm.handleSubmit(handleVerifyOtpSubmit)} className="space-y-4">
            <AccessibleFormField
              id="verify-phone"
              label={t("auth.phoneLabel")}
              error={otpForm.formState.errors.phone_number?.message}
              required
            >
              <div className="flex items-center gap-2">
                <Input
                  id="verify-phone"
                  type="tel"
                  placeholder="+919000000001"
                  className="min-w-0 flex-1"
                  {...otpForm.register("phone_number")}
                />
                <Button
                  type="button"
                  variant="outline"
                  disabled={otpSending || cooldownSeconds > 0}
                  className="shrink-0 whitespace-nowrap"
                  onClick={() => void handleRequestVerifyOtp()}
                >
                  {otpSending
                    ? t("auth.sendingOtp")
                    : cooldownSeconds > 0
                      ? `${t("auth.sendOtp")} (${cooldownSeconds}s)`
                      : t("auth.sendOtp")}
                </Button>
              </div>
            </AccessibleFormField>

            <AccessibleFormField
              id="verify-otp"
              label={t("auth.otpLabel")}
              error={otpForm.formState.errors.otp?.message}
              required
            >
              <OtpInput
                id="verify-otp"
                value={otpForm.watch("otp") ?? ""}
                onChange={(val) => otpForm.setValue("otp", val, { shouldValidate: true })}
                ariaLabel={t("auth.otpLabel")}
              />
            </AccessibleFormField>

            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={otpForm.formState.isSubmitting}
            >
              {t("auth.verifyPhoneButton")}
            </Button>
          </form>
        )}

        <p className="mt-4 text-center text-sm text-brand-ink-muted">
          {t("auth.registerSubtitle")}{" "}
          <Link to="/register" className="font-bold text-brand-primary underline">
            {t("nav.register")}
          </Link>
        </p>
      </Card>
    </div>
  );
}
