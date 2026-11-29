import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { env } from "@/lib/env";
import enCommon from "@/locales/en/common.json";
import hiCommon from "@/locales/hi/common.json";
import taCommon from "@/locales/ta/common.json";
import teCommon from "@/locales/te/common.json";

export type SupportedLocale = "te" | "en" | "hi" | "ta";

const SAVED_LOCALE_KEY = "polam_preferred_locale";

function getInitialLocale(): SupportedLocale {
  try {
    const saved = typeof localStorage !== "undefined" ? localStorage.getItem(SAVED_LOCALE_KEY) : null;
    if (saved === "te" || saved === "en" || saved === "hi" || saved === "ta") {
      return saved;
    }
  } catch {
    // Ignore storage errors
  }
  const def = env.VITE_DEFAULT_LOCALE;
  if (def === "te" || def === "en" || def === "hi" || def === "ta") {
    return def;
  }
  return "te";
}

export function setAppLanguage(lang: SupportedLocale): void {
  try {
    localStorage.setItem(SAVED_LOCALE_KEY, lang);
  } catch {
    // Ignore storage errors
  }
  if (typeof document !== "undefined") {
    document.documentElement.lang = lang;
  }
  void i18n.changeLanguage(lang);
}

void i18n.use(initReactI18next).init({
  resources: {
    en: { common: enCommon },
    te: { common: teCommon },
    hi: { common: hiCommon },
    ta: { common: taCommon },
  },
  lng: getInitialLocale(),
  fallbackLng: "en",
  defaultNS: "common",
  interpolation: {
    escapeValue: false,
  },
});

export default i18n;
