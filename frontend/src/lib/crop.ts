export interface CropNamed {
  crop_code?: string | null;
  crop_name_en?: string | null;
  crop_name_te?: string | null;
  crop_name_hi?: string | null;
  crop_name_ta?: string | null;
  code?: string | null;
  name_en?: string | null;
  name_te?: string | null;
  name_hi?: string | null;
  name_ta?: string | null;
}

export function getLocalizedCropName(
  item: CropNamed,
  language: string,
  fallback = "Produce Lot",
): string {
  const en = item.crop_name_en ?? item.name_en;
  const te = item.crop_name_te ?? item.name_te;
  const hi = item.crop_name_hi ?? item.name_hi;
  const ta = item.crop_name_ta ?? item.name_ta;
  const code = item.crop_code ?? item.code;

  if (language.startsWith("te")) {
    return te || en || code || fallback;
  }
  if (language.startsWith("hi")) {
    return hi || en || te || code || fallback;
  }
  if (language.startsWith("ta")) {
    return ta || en || te || code || fallback;
  }
  return en || te || code || fallback;
}
