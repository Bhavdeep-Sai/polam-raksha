import type { ReactNode } from "react";

import { Card } from "@/components/ui/card";

interface StatCardProps {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: ReactNode;
  className?: string;
}

export function StatCard({ label, value, hint, icon, className = "" }: StatCardProps) {
  return (
    <Card className={`flex flex-col justify-between gap-1 p-3 sm:gap-2 sm:p-5 ${className}`}>
      <div className="flex items-center justify-between gap-1.5 sm:gap-2">
        <span className="text-xs font-semibold text-brand-ink-muted sm:text-sm">
          {label}
        </span>
        {icon ? (
          <span className="text-brand-primary" aria-hidden="true">
            {icon}
          </span>
        ) : null}
      </div>
      <div className="text-lg font-bold text-brand-ink sm:text-2xl">{value}</div>
      {hint ? <p className="text-xs text-brand-ink-muted">{hint}</p> : null}
    </Card>
  );
}

