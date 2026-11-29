import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ProduceCard } from "@/components/common/ProduceCard";
import { getLocalizedCropName } from "@/lib/crop";
import "@/lib/i18n";

describe("Crop Name Resolution & Localization", () => {
  const brinjal = {
    crop_code: "BRINJAL",
    crop_name_en: "Brinjal",
    crop_name_te: "వంకాయ",
    crop_name_hi: "बैंगन",
    crop_name_ta: "கத்தரிக்காய்",
  };

  it("resolves canonical crop names in English, Telugu, Hindi, and Tamil", () => {
    expect(getLocalizedCropName(brinjal, "en")).toBe("Brinjal");
    expect(getLocalizedCropName(brinjal, "te")).toBe("వంకాయ");
    expect(getLocalizedCropName(brinjal, "hi")).toBe("बैंगन");
    expect(getLocalizedCropName(brinjal, "ta")).toBe("கத்தரிக்காய்");
  });

  it("falls back cleanly when crop metadata is missing instead of showing raw IDs", () => {
    expect(getLocalizedCropName({}, "en")).toBe("Produce Lot");
  });

  it("renders resolved crop name inside ProduceCard", () => {
    render(
      <ProduceCard
        title={getLocalizedCropName(brinjal, "en")}
        status="ACTIVE"
        availableGrams={60000}
        floorPricePaisePerKg={3500}
        approxLocation="Tenali, Guntur"
        spoilageDeadlineUtc="2026-11-29T10:00:00Z"
      />,
    );
    expect(screen.getByText("Brinjal")).toBeInTheDocument();
    expect(screen.queryByText(/Crop #/i)).not.toBeInTheDocument();
  });
});
