import { Languages } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Select } from "@/components/ui/select";
import { setAppLanguage, type SupportedLocale } from "@/lib/i18n";

const LANGUAGE_OPTIONS: Array<{ value: SupportedLocale; label: string }> = [
  { value: "te", label: "తెలుగు" },
  { value: "en", label: "English" },
  { value: "hi", label: "हिन्दी" },
  { value: "ta", label: "தமிழ்" },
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
    <Select
      ariaLabel={t("languageLabel")}
      value={currentLang}
      onChange={(val) => setAppLanguage(val as SupportedLocale)}
      options={LANGUAGE_OPTIONS}
      leadingIcon={<Languages className="h-4 w-4 text-brand-primary" aria-hidden="true" />}
    />
  );
}
