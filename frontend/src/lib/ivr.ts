const DEFAULT_IVR_CALLING_NUMBER = "04045900062";

export const IVR_CALLING_NUMBER: string =
  import.meta.env.VITE_IVR_PHONE_NUMBER?.trim() || DEFAULT_IVR_CALLING_NUMBER;

export function getIvrTelHref(phoneNumber: string = IVR_CALLING_NUMBER): string {
  const sanitized = phoneNumber.replace(/[^+\d]/g, "");
  return `tel:${sanitized || DEFAULT_IVR_CALLING_NUMBER}`;
}
