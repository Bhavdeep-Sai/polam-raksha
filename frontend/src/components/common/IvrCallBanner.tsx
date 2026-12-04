import { PhoneCall } from "lucide-react";
import { useTranslation } from "react-i18next";

import { IVR_CALLING_NUMBER, getIvrTelHref } from "@/lib/ivr";

interface IvrCallBannerProps {
  variant?: "default" | "compact";
  className?: string;
}

export function IvrCallBanner({
  variant = "default",
  className = "",
}: IvrCallBannerProps) {
  const { t } = useTranslation();
  const telHref = getIvrTelHref();

  if (variant === "compact") {
    return (
      <div
        className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-primary/25 bg-brand-muted/70 px-4 py-3 ${className}`}
      >
        <div className="flex items-center gap-2.5">
          <PhoneCall className="h-4 w-4 shrink-0 text-brand-primary" aria-hidden="true" />
          <div className="text-xs sm:text-sm">
            <span className="font-semibold text-brand-ink">{t("ivr.callBannerTitle")}: </span>
            <span className="font-mono font-bold text-brand-primary">{IVR_CALLING_NUMBER}</span>
          </div>
        </div>
        <a
          href={telHref}
          className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-brand-primary px-3.5 py-1.5 text-xs font-bold text-white shadow-sm transition hover:bg-brand-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-primary"
        >
          <PhoneCall className="h-3.5 w-3.5" aria-hidden="true" />
          {t("ivr.callNow", { phone: IVR_CALLING_NUMBER })}
        </a>
      </div>
    );
  }

  return (
    <div
      className={`flex flex-col gap-3 rounded-2xl border border-brand-primary/25 bg-brand-muted/60 p-4 sm:flex-row sm:items-center sm:justify-between ${className}`}
    >
      <div className="flex items-start gap-3">
        <div className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-primary/10">
          <PhoneCall className="h-5 w-5 text-brand-primary" aria-hidden="true" />
        </div>
        <div className="space-y-0.5">
          <h2 className="text-sm font-bold text-brand-ink sm:text-base">
            {t("ivr.callBannerTitle")}
          </h2>
          <p className="text-xs leading-relaxed text-brand-ink-muted sm:text-sm">
            {t("ivr.callBannerBody", { phone: IVR_CALLING_NUMBER })}
          </p>
        </div>
      </div>
      <a
        href={telHref}
        className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-brand-primary px-4 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-brand-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-primary"
      >
        <PhoneCall className="h-4 w-4" aria-hidden="true" />
        {t("ivr.callNow", { phone: IVR_CALLING_NUMBER })}
      </a>
    </div>
  );
}
