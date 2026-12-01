import { Bell, LogOut, Menu, X } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, useNavigate } from "react-router-dom";

import { LanguageSwitcher } from "@/components/layout/LanguageSwitcher";
import { NavIcon } from "@/components/layout/Sidebar";
import { Button } from "@/components/ui/button";
import { getDefaultRouteForRole, useAuth } from "@/features/auth/AuthContext";
import { NotificationCenter } from "@/features/notifications/NotificationCenter";
import { useMyNotificationsQuery } from "@/hooks/queries";
import type { NavItem } from "@/lib/navigation";
import { cn } from "@/lib/utils";

function HeaderNotificationsButton() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const notificationsQuery = useMyNotificationsQuery();
  const unreadCount = (notificationsQuery.data ?? []).filter(
    (n) => !n.is_read && n.status !== "ACKNOWLEDGED",
  ).length;

  return (
    <>
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-label={t("notifications.title", "Notifications & Alerts")}
        onClick={() => setOpen(true)}
        className="relative"
      >
        <Bell className="h-4 w-4" aria-hidden="true" />
        {unreadCount > 0 ? (
          <span className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-brand-primary px-1 text-[11px] font-bold text-white">
            {unreadCount}
          </span>
        ) : null}
      </Button>

      {open ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("notifications.title", "Notifications & Alerts")}
          className="fixed inset-0 z-50 flex items-start justify-end bg-black/40 p-4"
        >
          <div className="max-h-[85vh] w-full max-w-lg overflow-y-auto rounded-xl border border-brand-border bg-white p-4 shadow-xl">
            <div className="mb-3 flex justify-end">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setOpen(false)}
              >
                {t("common.close", "Close")}
              </Button>
            </div>
            <NotificationCenter />
          </div>
        </div>
      ) : null}
    </>
  );
}

interface HeaderProps {
  navItems?: NavItem[];
}

export function Header({ navItems = [] }: HeaderProps) {
  const { t } = useTranslation();
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const handleLogout = async () => {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
      navigate("/", { replace: true });
    }
  };

  return (
    <header className="sticky top-0 z-30 border-b border-brand-border bg-brand-surface">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-2.5 sm:gap-3 sm:px-4 sm:py-3">
        <div className="flex min-w-0 items-center gap-2 sm:gap-3">
          {navItems.length > 0 ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="min-h-10 shrink-0 px-2.5 md:hidden"
              aria-label={t("nav.mobileLabel", "Mobile navigation")}
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              {menuOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Menu className="h-5 w-5" aria-hidden="true" />
              )}
            </Button>
          ) : null}

          <Link
            to={user ? getDefaultRouteForRole(user.role) : "/"}
            className="flex min-w-0 items-center gap-2 rounded-lg focus-visible:outline-none sm:gap-2.5"
          >
            <img
              src="/logo.png"
              alt=""
              aria-hidden="true"
              className="h-9 w-9 shrink-0 object-contain sm:h-11 sm:w-11"
            />
            <div className="min-w-0">
              <img
                src="/logo-text.png"
                alt=""
                aria-hidden="true"
                className="h-5 w-auto max-w-[150px] object-contain sm:h-6 sm:max-w-[190px]"
              />
              <span className="sr-only">{t("appName")}</span>
              <span className="hidden text-xs font-medium text-brand-ink-muted sm:block">
                {t("tagline")}
              </span>
            </div>
          </Link>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          {isAuthenticated && user ? (
            <HeaderNotificationsButton />
          ) : null}
          <LanguageSwitcher />
          {isAuthenticated && user ? (
            <>
              <span className="hidden rounded-md border border-brand-border bg-brand-muted px-2.5 py-1 text-xs font-bold text-brand-ink md:inline-block">
                {user.full_name} ({t(`roles.${user.role}`)})
              </span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="hidden md:inline-flex"
                aria-label={t("nav.logout")}
                disabled={isLoggingOut}
                onClick={() => void handleLogout()}
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>{t("nav.logout")}</span>
              </Button>
            </>
          ) : (
            <div className="hidden items-center gap-2 sm:flex">
              <Link
                to="/login"
                className="inline-flex min-h-9 items-center rounded-lg px-3 py-1.5 text-sm font-semibold text-brand-primary hover:bg-brand-muted"
              >
                {t("nav.login")}
              </Link>
              <Link
                to="/register"
                className="inline-flex min-h-9 items-center rounded-lg bg-brand-primary px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-primary-hover"
              >
                {t("nav.register")}
              </Link>
            </div>
          )}
        </div>
      </div>

      {menuOpen && navItems.length > 0 ? (
        <nav
          aria-label={t("nav.mobileLabel", "Mobile navigation")}
          className="border-t border-brand-border bg-brand-surface px-3 py-3 md:hidden"
        >
          <div className="grid gap-1">
            {navItems.map((item) => (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path.split("/").length <= 2}
                onClick={() => setMenuOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm font-semibold transition-colors",
                    isActive
                      ? "bg-brand-primary text-white"
                      : "text-brand-ink hover:bg-brand-muted",
                  )
                }
              >
                <NavIcon icon={item.icon} className="h-4 w-4 shrink-0" />
                <span>{t(item.labelKey)}</span>
              </NavLink>
            ))}

            {isAuthenticated && user ? (
              <div className="mt-2 border-t border-brand-border pt-2">
                <div className="px-3 py-1.5 text-xs font-semibold text-brand-ink-muted">
                  {user.full_name} ({t(`roles.${user.role}`)})
                </div>
                <button
                  type="button"
                  disabled={isLoggingOut}
                  onClick={() => {
                    setMenuOpen(false);
                    void handleLogout();
                  }}
                  className="flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-semibold text-red-700 transition-colors hover:bg-red-50 disabled:opacity-50"
                >
                  <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{t("nav.logout")}</span>
                </button>
              </div>
            ) : null}
          </div>
        </nav>
      ) : null}
    </header>
  );
}

