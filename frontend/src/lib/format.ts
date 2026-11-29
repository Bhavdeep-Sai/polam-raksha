function toIntlLocale(locale: string): string {
  if (locale.startsWith("te")) return "te-IN";
  if (locale.startsWith("hi")) return "hi-IN";
  if (locale.startsWith("ta")) return "ta-IN";
  return "en-IN";
}

export function formatCurrencyPaise(paise: number, locale = "en-IN"): string {
  const rupees = paise / 100;
  return new Intl.NumberFormat(toIntlLocale(locale), {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: paise % 100 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(rupees);
}

export function formatQuantityGrams(grams: number, locale = "en"): string {
  const gramUnit = locale.startsWith("te")
    ? "గ్రా"
    : locale.startsWith("hi")
      ? "ग्रा"
      : locale.startsWith("ta")
        ? "கி"
        : "g";
  const kgUnit = locale.startsWith("te")
    ? "కిలో"
    : locale.startsWith("hi")
      ? "किग्रा"
      : locale.startsWith("ta")
        ? "கிகி"
        : "kg";

  if (grams < 1000) {
    return `${grams} ${gramUnit}`;
  }
  const kg = grams / 1000;
  const formatted = Number.isInteger(kg) ? kg.toString() : kg.toFixed(2).replace(/\.?0+$/, "");
  return `${formatted} ${kgUnit}`;
}

export function formatIstDateTime(utcIso: string, locale = "en"): string {
  const date = new Date(utcIso);
  if (Number.isNaN(date.getTime())) {
    return utcIso;
  }
  return new Intl.DateTimeFormat(toIntlLocale(locale), {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export interface CountdownResult {
  hours: number;
  minutes: number;
  isUrgent: boolean;
  isExpired: boolean;
}

export function computeCountdown(targetUtcIso: string, nowMs = Date.now()): CountdownResult {
  const targetMs = new Date(targetUtcIso).getTime();
  if (Number.isNaN(targetMs) || targetMs <= nowMs) {
    return { hours: 0, minutes: 0, isUrgent: true, isExpired: true };
  }
  const diffMinutes = Math.floor((targetMs - nowMs) / 60_000);
  const hours = Math.floor(diffMinutes / 60);
  const minutes = diffMinutes % 60;
  return {
    hours,
    minutes,
    isUrgent: hours < 6,
    isExpired: false,
  };
}
