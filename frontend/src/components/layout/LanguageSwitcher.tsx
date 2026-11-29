import { Languages } from "lucide-react";
import { useTranslation } from "react-i18next";

import { setAppLanguage, type SupportedLocale } from "@/lib/i18n";

const LANGUAGE_OPTIONS: Array<{ code: SupportedLocale; label: string }> = [
  { code: "te", label: "తెలుగు" },
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "ta", label: "தமிழ்" },
];

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const currentLang: SupportedLocale = i18n.language.startsWith("te")
    ? "te"
    : i18n.language.startsWith("hi")
      ? "hi"
      : i18n.language.startsWith("ta")
        ? "ta"
        : "en";

  return (
    <div className="inline-flex items-center gap-1.5 rounded-lg border border-brand-border bg-white px-2.5 py-1">
      <Languages className="h-4 w-4 shrink-0 text-brand-primary" aria-hidden="true" />
      <select
        aria-label={t("languageLabel")}
        value={currentLang}
        onChange={(e) => setAppLanguage(e.target.value as SupportedLocale)}
        className="min-h-8 bg-transparent pr-1 text-sm font-semibold text-brand-ink focus:outline-none"
      >
        {LANGUAGE_OPTIONS.map((opt) => (
          <option key={opt.code} value={opt.code}>
            {opt.label}
          </option>
        ))}
      </select>
    </div>
  );
}
