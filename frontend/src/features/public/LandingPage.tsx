import {
  ArrowRight,
  CheckCircle2,
  Gavel,
  MapPin,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
  Sprout,
  Timer,
  TrendingUp,
  Truck,
  Users,
  Zap,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { IvrCallBanner } from "@/components/common/IvrCallBanner";
import { LoadingSkeleton } from "@/components/common/LoadingSkeleton";
import { ProduceCard } from "@/components/common/ProduceCard";
import { getLocalizedCropName } from "@/lib/crop";
import { VoicePrompt } from "@/components/common/VoicePrompt";
import { usePublicListingsQuery } from "@/hooks/queries";

/* ------------------------------------------------------------------ */
/*  Sub-components                                                      */
/* ------------------------------------------------------------------ */

function StatPill({
  value,
  label,
  icon: Icon,
}: {
  value: string;
  label: string;
  icon: React.ElementType;
}) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-brand-border bg-brand-surface px-4 py-3 shadow-sm">
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-primary/10">
        <Icon className="h-5 w-5 text-brand-primary" aria-hidden="true" />
      </div>
      <div>
        <p className="text-xl font-bold leading-none text-brand-ink">{value}</p>
        <p className="mt-0.5 text-xs font-medium text-brand-ink-muted">{label}</p>
      </div>
    </div>
  );
}

function FeatureCard({
  icon: Icon,
  title,
  body,
  accent = false,
}: {
  icon: React.ElementType;
  title: string;
  body: string;
  accent?: boolean;
}) {
  return (
    <div
      className={`group relative overflow-hidden rounded-2xl border p-6 transition-shadow hover:shadow-md ${
        accent
          ? "border-brand-primary/30 bg-brand-primary text-white"
          : "border-brand-border bg-brand-surface"
      }`}
    >
      <div
        className={`mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl ${
          accent ? "bg-white/20" : "bg-brand-primary/10"
        }`}
      >
        <Icon
          className={`h-5 w-5 ${accent ? "text-white" : "text-brand-primary"}`}
          aria-hidden="true"
        />
      </div>
      <h3
        className={`mb-2 text-base font-bold leading-snug ${
          accent ? "text-white" : "text-brand-ink"
        }`}
      >
        {title}
      </h3>
      <p className={`text-sm leading-relaxed ${accent ? "text-white/80" : "text-brand-ink-muted"}`}>
        {body}
      </p>
    </div>
  );
}

function StepCard({
  number,
  icon: Icon,
  title,
  body,
}: {
  number: number;
  icon: React.ElementType;
  title: string;
  body: string;
}) {
  return (
    <div className="relative flex gap-4">
      {/* Connector line */}
      {number < 3 && (
        <div className="absolute left-5 top-10 h-full w-px bg-brand-border" aria-hidden="true" />
      )}
      <div className="relative z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-full border-2 border-brand-primary bg-brand-surface text-sm font-bold text-brand-primary shadow-sm">
        {number}
      </div>
      <div className="pb-8">
        <div className="mb-1.5 flex items-center gap-2">
          <Icon className="h-4 w-4 text-brand-secondary" aria-hidden="true" />
          <h3 className="text-base font-bold text-brand-ink">{title}</h3>
        </div>
        <p className="text-sm leading-relaxed text-brand-ink-muted">{body}</p>
      </div>
    </div>
  );
}

function ChannelCard({
  icon: Icon,
  title,
  body,
}: {
  icon: React.ElementType;
  title: string;
  body: string;
}) {
  return (
    <div className="flex gap-4 rounded-xl border border-brand-border bg-brand-surface p-4">
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-accent/20">
        <Icon className="h-5 w-5 text-brand-accent" aria-hidden="true" />
      </div>
      <div>
        <p className="text-sm font-bold text-brand-ink">{title}</p>
        <p className="mt-0.5 text-xs leading-relaxed text-brand-ink-muted">{body}</p>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main page                                                           */
/* ------------------------------------------------------------------ */

export function LandingPage() {
  const { t, i18n } = useTranslation();
  const listingsQuery = usePublicListingsQuery();

  return (
    <div className="space-y-16 pb-16">
      {/* ── Hero ── */}
      <section className="relative overflow-hidden rounded-2xl bg-brand-primary px-6 py-12 sm:px-10 sm:py-16">
        {/* Decorative background blobs */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 -top-20 h-72 w-72 rounded-full bg-brand-secondary/30 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-16 left-10 h-56 w-56 rounded-full bg-brand-accent/20 blur-2xl"
        />

        <div className="relative max-w-2xl space-y-6">
          {/* Badge */}
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/30 bg-white/15 px-3 py-1 text-xs font-semibold text-white backdrop-blur-sm">
              <Sprout className="h-3.5 w-3.5" aria-hidden="true" />
              {t("landing.heroBadge")}
            </span>
            <VoicePrompt text={`${t("landing.heroTitle")}. ${t("landing.heroBody")}`} />
          </div>

          <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-white sm:text-4xl lg:text-5xl">
            {t("landing.heroTitle")}
          </h1>
          <p className="max-w-xl text-base leading-relaxed text-white/80 sm:text-lg">
            {t("landing.heroBody")}
          </p>

          {/* CTAs */}
          <div className="flex flex-wrap gap-3 pt-1">
            <Link
              to="/register?role=FARMER"
              className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-white px-6 py-3 text-base font-bold text-brand-primary shadow-sm transition hover:bg-brand-muted"
            >
              <Sprout className="h-4 w-4" aria-hidden="true" />
              {t("landing.ctaFarmer")}
            </Link>
            <Link
              to="/register?role=BUYER"
              className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-white/40 bg-white/10 px-6 py-3 text-base font-bold text-white backdrop-blur-sm transition hover:bg-white/20"
            >
              <Gavel className="h-4 w-4" aria-hidden="true" />
              {t("landing.ctaBuyer")}
            </Link>
            <Link
              to="/login"
              className="inline-flex min-h-12 items-center gap-1.5 rounded-xl px-5 py-3 text-base font-semibold text-white/80 transition hover:text-white"
            >
              {t("landing.ctaLogin")}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>

        {/* Stats row */}
        <div className="relative mt-10 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatPill value="72h" label={t("landing.stat1")} icon={Timer} />
          <StatPill value="100%" label={t("landing.stat2")} icon={ShieldCheck} />
          <StatPill value="OR-Tools" label={t("landing.stat3")} icon={Zap} />
          <StatPill value="Telugu + EN" label={t("landing.stat4")} icon={Users} />
        </div>
      </section>

      {/* ── Problem statement ── */}
      <section className="grid gap-6 md:grid-cols-2">
        <div className="space-y-3 rounded-2xl border border-brand-accent/40 bg-amber-50/70 p-6">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-brand-accent/20">
            <TrendingUp className="h-5 w-5 text-brand-accent" aria-hidden="true" />
          </div>
          <h2 className="text-xl font-bold text-brand-ink">{t("landing.problemTitle")}</h2>
          <p className="text-sm leading-relaxed text-brand-ink-muted">{t("landing.problemBody")}</p>
          <div className="flex flex-col gap-2 pt-1">
            {[t("landing.problemPoint1"), t("landing.problemPoint2"), t("landing.problemPoint3")].map(
              (point) => (
                <div key={point} className="flex items-start gap-2">
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-brand-accent"
                    aria-hidden="true"
                  />
                  <span className="text-sm text-brand-ink-muted">{point}</span>
                </div>
              ),
            )}
          </div>
        </div>

        <div className="space-y-3 rounded-2xl border border-brand-primary/20 bg-brand-surface p-6">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-brand-primary/10">
            <PhoneCall className="h-5 w-5 text-brand-primary" aria-hidden="true" />
          </div>
          <h2 className="text-xl font-bold text-brand-ink">{t("landing.accessibilityTitle")}</h2>
          <p className="text-sm leading-relaxed text-brand-ink-muted">
            {t("landing.accessibilityBody")}
          </p>
          <div className="mt-3 grid gap-2">
            <ChannelCard
              icon={PhoneCall}
              title={t("landing.channel1Title")}
              body={t("landing.channel1Body")}
            />
            <ChannelCard
              icon={Users}
              title={t("landing.channel2Title")}
              body={t("landing.channel2Body")}
            />
          </div>
          <IvrCallBanner variant="compact" className="mt-2" />
        </div>
      </section>

      {/* ── Features grid ── */}
      <section aria-labelledby="features-heading" className="space-y-6">
        <div className="space-y-1">
          <p className="text-xs font-bold uppercase tracking-widest text-brand-secondary">
            {t("landing.featuresEyebrow")}
          </p>
          <h2 id="features-heading" className="text-2xl font-bold text-brand-ink sm:text-3xl">
            {t("landing.featuresTitle")}
          </h2>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <FeatureCard
            icon={Gavel}
            title={t("landing.feature1Title")}
            body={t("landing.feature1Body")}
            accent
          />
          <FeatureCard
            icon={Zap}
            title={t("landing.feature2Title")}
            body={t("landing.feature2Body")}
          />
          <FeatureCard
            icon={Truck}
            title={t("landing.feature3Title")}
            body={t("landing.feature3Body")}
          />
          <FeatureCard
            icon={RefreshCw}
            title={t("landing.feature4Title")}
            body={t("landing.feature4Body")}
          />
          <FeatureCard
            icon={MapPin}
            title={t("landing.feature5Title")}
            body={t("landing.feature5Body")}
          />
          <FeatureCard
            icon={ShieldCheck}
            title={t("landing.feature6Title")}
            body={t("landing.feature6Body")}
          />
        </div>
      </section>

      {/* ── How it works ── */}
      <section aria-labelledby="how-it-works-heading" className="grid gap-10 md:grid-cols-2">
        <div className="space-y-4">
          <div className="space-y-1">
            <p className="text-xs font-bold uppercase tracking-widest text-brand-secondary">
              {t("landing.howEyebrow")}
            </p>
            <h2 id="how-it-works-heading" className="text-2xl font-bold text-brand-ink sm:text-3xl">
              {t("landing.howTitle")}
            </h2>
            <p className="text-sm leading-relaxed text-brand-ink-muted">{t("landing.howSubtitle")}</p>
          </div>
        </div>

        <div>
          <StepCard
            number={1}
            icon={Sprout}
            title={t("landing.howStep1Title")}
            body={t("landing.howStep1Body")}
          />
          <StepCard
            number={2}
            icon={Gavel}
            title={t("landing.howStep2Title")}
            body={t("landing.howStep2Body")}
          />
          <StepCard
            number={3}
            icon={RefreshCw}
            title={t("landing.howStep3Title")}
            body={t("landing.howStep3Body")}
          />
        </div>
      </section>

      {/* ── Live Listings ── */}
      <section aria-labelledby="live-listings-heading" className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="space-y-1">
            <p className="text-xs font-bold uppercase tracking-widest text-brand-secondary">
              {t("landing.listingsEyebrow")}
            </p>
            <h2 id="live-listings-heading" className="text-2xl font-bold text-brand-ink sm:text-3xl">
              {t("landing.liveListingsTitle")}
            </h2>
          </div>
          <Link
            to="/register?role=BUYER"
            className="inline-flex items-center gap-1.5 rounded-lg border border-brand-primary px-4 py-2 text-sm font-semibold text-brand-primary transition hover:bg-brand-primary hover:text-white"
          >
            {t("landing.viewAllListings")}
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>

        {listingsQuery.isPending ? (
          <LoadingSkeleton rows={2} />
        ) : listingsQuery.isError ? (
          <ErrorState
            message={listingsQuery.error.message}
            onRetry={() => void listingsQuery.refetch()}
          />
        ) : listingsQuery.data.length === 0 ? (
          <EmptyState title={t("landing.liveListingsEmpty")} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {listingsQuery.data.map((item) => (
              <ProduceCard
                key={item.id}
                title={getLocalizedCropName(item, i18n.language)}
                status={item.status}
                availableGrams={item.available_quantity_grams}
                floorPricePaisePerKg={item.floor_price_paise_per_kg}
                approxLocation={item.approx_location_label}
                spoilageDeadlineUtc={item.spoilage_deadline_at}
                isSimulated={item.is_simulated}
              />
            ))}
          </div>
        )}
      </section>

      {/* ── Trust & CTA ── */}
      <section className="overflow-hidden rounded-2xl bg-brand-primary/5 border border-brand-primary/15">
        <div className="grid md:grid-cols-2">
          {/* Trust points */}
          <div className="space-y-4 p-8">
            <h2 className="text-xl font-bold text-brand-ink">{t("landing.trustTitle")}</h2>
            {[
              t("landing.trust1"),
              t("landing.trust2"),
              t("landing.trust3"),
              t("landing.trust4"),
            ].map((item) => (
              <div key={item} className="flex items-start gap-3">
                <CheckCircle2
                  className="mt-0.5 h-5 w-5 shrink-0 text-brand-primary"
                  aria-hidden="true"
                />
                <span className="text-sm leading-relaxed text-brand-ink-muted">{item}</span>
              </div>
            ))}
          </div>

          {/* Final CTA box */}
          <div className="flex flex-col items-start justify-center gap-5 border-t border-brand-primary/15 bg-brand-primary p-8 md:border-l md:border-t-0">
            <div>
              <h2 className="text-xl font-bold text-white">{t("landing.ctaBoxTitle")}</h2>
              <p className="mt-1 text-sm text-white/75">{t("landing.ctaBoxBody")}</p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link
                to="/register?role=FARMER"
                className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 text-sm font-bold text-brand-primary shadow-sm transition hover:bg-brand-muted"
              >
                <Sprout className="h-4 w-4" aria-hidden="true" />
                {t("landing.ctaFarmer")}
              </Link>
              <Link
                to="/register?role=BUYER"
                className="inline-flex items-center gap-2 rounded-xl border border-white/40 bg-white/10 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-white/20"
              >
                <Gavel className="h-4 w-4" aria-hidden="true" />
                {t("landing.ctaBuyer")}
              </Link>
            </div>
            <p className="text-xs text-white/50">{t("landing.contactBody")}</p>
          </div>
        </div>
      </section>
    </div>
  );
}
