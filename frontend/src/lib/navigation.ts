import type { UserRole } from "@/services/api";

export interface NavItem {
  path: string;
  labelKey: string;
  icon:
    | "home"
    | "sprout"
    | "gavel"
    | "package"
    | "clipboard"
    | "trending"
    | "volume"
    | "search"
    | "shield"
    | "users"
    | "activity"
    | "alert";
}

export const PUBLIC_NAV: NavItem[] = [
  { path: "/", labelKey: "nav.home", icon: "home" },
  { path: "/login", labelKey: "nav.login", icon: "users" },
  { path: "/register", labelKey: "nav.register", icon: "sprout" },
];

export const ROLE_NAV: Record<UserRole, NavItem[]> = {
  FARMER: [
    { path: "/farmer", labelKey: "nav.farmer.sell", icon: "sprout" },
    { path: "/farmer/auctions", labelKey: "nav.farmer.auctions", icon: "gavel" },
    { path: "/farmer/offers", labelKey: "nav.farmer.offers", icon: "package" },
    { path: "/farmer/orders", labelKey: "nav.farmer.orders", icon: "clipboard" },
    { path: "/farmer/prices", labelKey: "nav.farmer.prices", icon: "trending" },
    { path: "/farmer/profile", labelKey: "nav.profile", icon: "users" },
  ],
  BUYER: [
    { path: "/buyer", labelKey: "nav.buyer.discover", icon: "search" },
    { path: "/buyer/auctions", labelKey: "nav.buyer.auctions", icon: "gavel" },
    { path: "/buyer/bids", labelKey: "nav.buyer.bids", icon: "trending" },
    { path: "/buyer/commitments", labelKey: "nav.buyer.commitments", icon: "clipboard" },
    { path: "/buyer/orders", labelKey: "nav.buyer.orders", icon: "package" },
    { path: "/buyer/reliability", labelKey: "nav.buyer.reliability", icon: "shield" },
    { path: "/buyer/profile", labelKey: "nav.profile", icon: "users" },
  ],
  OPERATOR: [
    { path: "/operator", labelKey: "nav.operator.registerFarmer", icon: "users" },
    { path: "/operator/list-produce", labelKey: "nav.operator.listProduce", icon: "sprout" },
    { path: "/operator/orders", labelKey: "nav.operator.orders", icon: "package" },
    { path: "/operator/history", labelKey: "nav.operator.history", icon: "clipboard" },
  ],
  ADMIN: [
    { path: "/admin", labelKey: "nav.admin.users", icon: "users" },
    { path: "/admin/auctions", labelKey: "nav.admin.auctions", icon: "gavel" },
    { path: "/admin/failed-collections", labelKey: "nav.admin.failedCollections", icon: "alert" },
    { path: "/admin/recovery", labelKey: "nav.admin.recovery", icon: "activity" },
    { path: "/admin/crops", labelKey: "nav.admin.crops", icon: "sprout" },
    { path: "/admin/analytics", labelKey: "nav.admin.analytics", icon: "trending" },
    { path: "/admin/audit", labelKey: "nav.admin.audit", icon: "clipboard" },
    { path: "/admin/system", labelKey: "nav.system", icon: "activity" },
  ],
};

