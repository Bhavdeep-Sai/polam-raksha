import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import { AccessibleFormField } from "@/components/common/AccessibleFormField";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const bidSchema = z
  .object({
    bidPriceRupeesPerKg: z.coerce.number().positive(),
    requestedKg: z.coerce.number().positive(),
    minAcceptableKg: z.coerce.number().positive(),
    collectionHoursFromNow: z.coerce.number().min(0.5).max(168),
    standbyHoursFromNow: z.coerce.number().min(0.5).max(168),
    estimatedTransportRupees: z.coerce.number().min(0).default(0),
  })
  .refine((val) => val.minAcceptableKg <= val.requestedKg, {
    path: ["minAcceptableKg"],
    message: "Minimum acceptable quantity cannot exceed requested quantity",
  });

export type BidFormValues = z.infer<typeof bidSchema>;

interface BidFormProps {
  minBidPaisePerKg: number;
  maxAvailableGrams?: number;
  disabled?: boolean;
  onSubmitBid: (payload: {
    bidPricePaisePerKg: number;
    requestedQuantityGrams: number;
    minAcceptableGrams: number;
    collectionHoursFromNow: number;
    standbyHoursFromNow: number;
    estimatedTransportCostPaise: number;
  }) => void;
}

export function BidForm({
  minBidPaisePerKg,
  maxAvailableGrams,
  disabled = false,
  onSubmitBid,
}: BidFormProps) {
  const { t } = useTranslation();
  const maxAvailableKg =
    maxAvailableGrams && maxAvailableGrams > 0
      ? Math.floor(maxAvailableGrams / 1000)
      : undefined;
  const defaultRequestedKg = maxAvailableKg ? Math.min(50, maxAvailableKg) : 50;
  const defaultMinAcceptableKg = maxAvailableKg
    ? Math.min(25, Math.max(1, Math.floor(defaultRequestedKg / 2)))
    : 25;

  const schemaWithMax = maxAvailableKg
    ? bidSchema.refine((val) => val.requestedKg <= maxAvailableKg, {
        path: ["requestedKg"],
        message: `Requested quantity cannot exceed available inventory (${maxAvailableKg} kg)`,
      })
    : bidSchema;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<BidFormValues>({
    resolver: zodResolver(schemaWithMax),
    defaultValues: {
      bidPriceRupeesPerKg: Math.ceil(minBidPaisePerKg / 100),
      requestedKg: defaultRequestedKg,
      minAcceptableKg: defaultMinAcceptableKg,
      collectionHoursFromNow: 3,
      standbyHoursFromNow: 6,
      estimatedTransportRupees: 0,
    },
  });

  const handleFormSubmit = (values: BidFormValues) => {
    onSubmitBid({
      bidPricePaisePerKg: Math.round(values.bidPriceRupeesPerKg * 100),
      requestedQuantityGrams: Math.round(values.requestedKg * 1000),
      minAcceptableGrams: Math.round(values.minAcceptableKg * 1000),
      collectionHoursFromNow: values.collectionHoursFromNow,
      standbyHoursFromNow: values.standbyHoursFromNow,
      estimatedTransportCostPaise: Math.round(values.estimatedTransportRupees * 100),
    });
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-4">
      <AccessibleFormField
        id="bid-price"
        label={t("auction.bidPriceLabel")}
        error={errors.bidPriceRupeesPerKg?.message}
        required
      >
        <Input
          id="bid-price"
          type="number"
          step="0.5"
          min="1"
          disabled={disabled}
          {...register("bidPriceRupeesPerKg")}
        />
      </AccessibleFormField>

      <div className="grid gap-4 sm:grid-cols-2">
        <AccessibleFormField
          id="bid-requested-kg"
          label={t("auction.requestedQtyLabel")}
          hint={maxAvailableKg ? `Max available: ${maxAvailableKg} kg` : undefined}
          error={errors.requestedKg?.message}
          required
        >
          <Input
            id="bid-requested-kg"
            type="number"
            step="1"
            min="1"
            max={maxAvailableKg}
            disabled={disabled}
            {...register("requestedKg")}
          />
        </AccessibleFormField>

        <AccessibleFormField
          id="bid-min-kg"
          label={t("auction.minAcceptableQtyLabel")}
          error={errors.minAcceptableKg?.message}
          required
        >
          <Input
            id="bid-min-kg"
            type="number"
            step="1"
            min="1"
            max={maxAvailableKg}
            disabled={disabled}
            {...register("minAcceptableKg")}
          />
        </AccessibleFormField>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <AccessibleFormField
          id="bid-collection-hours"
          label={t("auction.collectionEtaLabel", "Pickup ETA (hours)")}
          error={errors.collectionHoursFromNow?.message}
          required
        >
          <Input
            id="bid-collection-hours"
            type="number"
            step="0.5"
            min="0.5"
            disabled={disabled}
            {...register("collectionHoursFromNow")}
          />
        </AccessibleFormField>

        <AccessibleFormField
          id="bid-standby-hours"
          label={t("auction.standbyHoursLabel", "Standby valid (hours)")}
          error={errors.standbyHoursFromNow?.message}
          required
        >
          <Input
            id="bid-standby-hours"
            type="number"
            step="0.5"
            min="0.5"
            disabled={disabled}
            {...register("standbyHoursFromNow")}
          />
        </AccessibleFormField>

        <AccessibleFormField
          id="bid-transport-rupees"
          label={t("auction.privateTransportEstimate", "Your transport est. (₹)")}
          hint={t(
            "auction.transportPaidByBuyerHint",
            "Buyer arranges & pays pickup; never deducted from farmer.",
          )}
          error={errors.estimatedTransportRupees?.message}
        >
          <Input
            id="bid-transport-rupees"
            type="number"
            step="10"
            min="0"
            disabled={disabled}
            {...register("estimatedTransportRupees")}
          />
        </AccessibleFormField>
      </div>

      <Button type="submit" disabled={disabled || isSubmitting} className="w-full sm:w-auto">
        {t("auction.submitBid")}
      </Button>
    </form>
  );
}
