"use client";

import {
  Briefcase, Building2, CalendarDays, ChevronRight, HardHat, Home, KeyRound, LayoutDashboard, LogOut, Menu, Plus,
  Receipt, ShieldCheck, Sparkles, User, UserCog, Users, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useAuth } from "@/lib/auth";
import { ChangePasswordDialog } from "./ChangePassword";
import { EnvironmentBadge } from "./EnvironmentBadge";
import { SyncBanner } from "./SyncBanner";
import { Spinner } from "./ui";

type NavItem = { href: string; label: string; icon: typeof HardHat; feature: string | null; ai?: boolean };

/* ONE navigation for the whole site — the green Access-style button strip. */
const NAV: NavItem[] = [
  { href: "/", label: "Home", icon: Home, feature: null },
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, feature: null },
  { href: "/employees", label: "Employees", icon: HardHat, feature: "employees.view" },
  { href: "/customers", label: "Customers", icon: Building2, feature: "customers.view" },
  { href: "/projects", label: "Jobs", icon: Briefcase, feature: "projects.view" },
  { href: "/tracking", label: "Weekly Tracking", icon: CalendarDays, feature: "tracking.view" },
  { href: "/accounts-receivable", label: "Accounts Receivable", icon: Receipt, feature: "financials.view" },
  { href: "/search", label: "AI Search", icon: Sparkles, feature: "ai.search", ai: true },
  { href: "/users", label: "Users", icon: UserCog, feature: "users.manage" },
  { href: "/system", label: "System", icon: ShieldCheck, feature: "users.manage" },
];

const CREATE = [
  { href: "/employees/new", label: "Employee", icon: HardHat, feature: "employees.edit" },
  { href: "/customers/new", label: "Customer", icon: Building2, feature: "customers.edit" },
  { href: "/projects/new", label: "Job", icon: Briefcase, feature: "projects.edit" },
];

const SEGMENT_LABELS: Record<string, string> = {
  dashboard: "Dashboard", search: "AI Search", employees: "Employees", customers: "Customers", projects: "Jobs",
  tracking: "Weekly Tracking", "accounts-receivable": "Accounts Receivable", users: "Users & Permissions",
  system: "System status", new: "New",
};

export function AppShell({ children, chrome = true }: { children: ReactNode; chrome?: boolean }) {
  const { user, loading, logout, hasFeature, mustChangePassword, passwordChanged, lookups, accessMode, searchOnly } = useAuth();
  const [passwordOpen, setPasswordOpen] = useState(false);
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  // The "login" mode has a sign-in page and the "passcode" mode the password screen (both at /login). In the demo
  // ("open") and behind the company gateway there is none.
  useEffect(() => {
    if (!loading && !user && (accessMode === "login" || accessMode === "passcode")) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, user, router, pathname, accessMode]);

  useEffect(() => { setMobileOpen(false); }, [pathname]);

  // Re-apply the saved Screen Size preset (the home screen's Screen Size buttons) on every page.
  useEffect(() => { import("@/lib/uiprefs").then((p) => p.initZoom()); }, []);

  if (loading || !user) {
    const waiting = loading || accessMode === "login" || accessMode === "passcode";
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-[#a7da4f] px-6 text-center">
        <div className="card p-8">
          <img src="/brand/mclabor-logo.png" alt="MC Labor Sources Inc." className="mx-auto h-8 w-auto" />
          {waiting ? <div className="mt-2 flex justify-center"><Spinner label="Opening…" /></div> : (
            <div className="mt-4 max-w-md">
              <h1 className="text-lg font-bold text-slate-900">
                {accessMode === "gateway" ? "This site opens only through the company gateway" : "The site cannot reach its server"}
              </h1>
              <p className="mt-2 text-sm text-slate-600">
                {accessMode === "gateway"
                  ? "Connect to the company VPN and open the site from the company portal. If you are connected and still see this, your e-mail address is not on the list of approved office staff."
                  : process.env.NEXT_PUBLIC_API_URL
                    ? "The backend is not answering. Start it (or ask whoever runs this PC to), then reload this page."
                    : "The website's server is not answering right now (it may be restarting). Wait a minute, then try again. If this keeps happening, tell the office."}
              </p>
              <button type="button" className="btn-primary mt-5 h-10 px-5" onClick={() => window.location.reload()}>Try again</button>
            </div>
          )}
        </div>
      </div>
    );
  }

  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  const items = NAV.filter((n) => !n.feature || hasFeature(n.feature));

  if (!chrome) {
    // A full-screen page (the Access-replica Weekly Tracking screen): same sign-in gate and
    // password dialog, no website header/nav/footer around it.
    return (
      <div className="min-h-screen bg-[#a7da4f]">
        {accessMode === "login" && (passwordOpen || mustChangePassword) && (
          <ChangePasswordDialog forced={mustChangePassword} onClose={() => setPasswordOpen(false)} onDone={() => { passwordChanged(); setPasswordOpen(false); }} />
        )}
        {children}
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#a7da4f]">
      <TopBar
        pathname={pathname}
        onMenu={() => setMobileOpen(true)}
        canAi={hasFeature("ai.search")}
        creates={CREATE.filter((c) => hasFeature(c.feature))}
        email={user.OfficeStaffEmail}
        onLogout={logout}
        onChangePassword={() => setPasswordOpen(true)}
        signIn={accessMode === "login"}
        environment={lookups?.environment}
      />

      {/* Green Access-style navigation strip — the same on every page */}
      <div className="overflow-x-auto border-b border-[#8fbf3f] bg-[#a7da4f] px-2 py-2 md:px-4">
        <nav className="flex min-w-max items-center gap-1.5" aria-label="Main">
          {items.map((n) => (
            <Link key={n.href} href={n.href} className="anav-btn" aria-current={isActive(n.href) ? "page" : undefined}>
              <n.icon className="h-3.5 w-3.5" aria-hidden />
              {n.label}
              {n.ai && <span className="ai-gradient rounded-[2px] px-1 py-px text-[9px] font-bold text-white">AI</span>}
            </Link>
          ))}
        </nav>
      </div>

      {/* Mobile menu drawer (same links, bigger targets) */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-slate-900/40 animate-fade-in" onClick={() => setMobileOpen(false)} />
          <aside className="relative h-full w-64 overflow-y-auto border-r border-[#9aa88a] bg-white animate-slide-in">
            <div className="flex items-center justify-between border-b border-[#d8ddd3] px-4 py-3">
              <img src="/brand/mclabor-logo.png" alt="MC Labor Sources Inc." className="h-6 w-auto" />
              <button type="button" onClick={() => setMobileOpen(false)} className="rounded-[2px] p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Close menu"><X className="h-4 w-4" /></button>
            </div>
            <nav className="p-2" aria-label="Mobile">
              {items.map((n) => (
                <Link key={n.href} href={n.href} aria-current={isActive(n.href) ? "page" : undefined} className="nav-link">
                  <n.icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
                  <span>{n.label}</span>
                  {n.ai && <span className="ai-gradient ml-auto rounded-[2px] px-1.5 py-px text-[10px] font-bold text-white">AI</span>}
                </Link>
              ))}
            </nav>
          </aside>
        </div>
      )}

      {accessMode === "login" && (passwordOpen || mustChangePassword) && (
        <ChangePasswordDialog forced={mustChangePassword} onClose={() => setPasswordOpen(false)} onDone={() => { passwordChanged(); setPasswordOpen(false); }} />
      )}
      <SyncBanner />
      <main className="mx-auto w-full max-w-[1480px] flex-1 px-3 py-5 md:px-6 animate-fade-in">{children}</main>
      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[#bdbdbd] bg-[#f4f4f4] px-4 py-2 text-[11px] text-slate-600">
        <span>© MC Labor Sources, Inc. · Office workspace</span>
        <span>{searchOnly ? "Search-only copy of the office McLabor system, refreshed twice a day; records are changed in the office" : lookups?.environment === "production" ? "Connected to the LIVE McLabor database" : lookups?.environment === "staging" ? "STAGING: restored copy of the McLabor database, not the live one" : "Demo build with synthetic data, not connected to the McLabor database"}</span>
      </footer>
    </div>
  );
}

function TopBar({ pathname, onMenu, canAi, creates, email, onLogout, onChangePassword, signIn, environment }: {
  pathname: string; onMenu: () => void; canAi: boolean; creates: typeof CREATE; email: string | null; onLogout: () => void; onChangePassword: () => void; signIn: boolean; environment?: string;
}) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [menu, setMenu] = useState<"create" | "user" | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const onSearchPage = pathname.startsWith("/search");
  const segments = pathname.split("/").filter(Boolean);
  const entity = ["employees", "customers", "projects"].includes(segments[0]) ? segments[0] : null;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); if (onSearchPage) document.querySelector<HTMLTextAreaElement>('textarea[aria-label="AI search prompt"]')?.focus(); else inputRef.current?.focus(); }
      if (e.key === "Escape") setMenu(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onSearchPage]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = q.trim();
    if (!text) return;
    setQ("");
    router.push(`/search?q=${encodeURIComponent(text)}${entity ? `&entity=${entity}` : ""}`);
  };

  const crumbs = [{ href: "/", label: "Home" }, ...segments.map((s, i) => ({ href: "/" + segments.slice(0, i + 1).join("/"), label: SEGMENT_LABELS[s] ?? (/^\d+$/.test(s) ? `#${s}` : s) }))];

  return (
    <header className="sticky top-0 z-40 flex h-14 items-center gap-3 border-b border-[#c4c4c4] bg-white px-3 md:px-6">
      <button type="button" onClick={onMenu} className="rounded-[2px] p-1.5 text-slate-600 hover:bg-slate-100 md:hidden" aria-label="Open menu"><Menu className="h-5 w-5" /></button>
      <Link href="/" className="flex shrink-0 items-center gap-2" aria-label="MC Labor Sources home">
        <img src="/brand/mclabor-mark.png" alt="" className="h-7 w-7 object-contain sm:hidden" aria-hidden />
        <img src="/brand/mc-eagle.png" alt="" className="hidden h-8 w-auto object-contain sm:block" aria-hidden />
        <span className="hidden text-[15px] font-bold tracking-tight text-slate-900 sm:inline">
          Mc Labor Sources, Inc.
        </span>
      </Link>

      <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1 border-l border-[#d8ddd3] pl-3 text-sm lg:flex">
        {crumbs.map((c, i) => (
          <span key={c.href} className="flex min-w-0 items-center gap-1">
            {i > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-300" aria-hidden />}
            {i === crumbs.length - 1
              ? <span className="truncate font-bold text-slate-900">{c.label}</span>
              : <Link href={c.href} className="truncate text-slate-500 hover:text-slate-900">{c.label}</Link>}
          </span>
        ))}
      </nav>

      <EnvironmentBadge environment={environment} className="hidden sm:inline-flex" />

      {/* flex-1 + max-width (not a fixed width): the Ask-AI box keeps its usual size but may shrink,
          so the bar never pushes the page wider at large Screen Size zoom presets on small screens */}
      <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-2">
        {canAi && !onSearchPage && (
          <form onSubmit={submit} className="relative w-full min-w-0 max-w-md lg:max-w-[20rem]">
            <Sparkles className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-brand-500" aria-hidden />
            <input ref={inputRef} value={q} onChange={(e) => setQ(e.target.value)} placeholder={`Ask AI${entity ? ` about ${entity === "projects" ? "jobs" : entity}` : ""}…`} aria-label="Ask AI search"
              className="h-9 w-full rounded-[2px] border border-[#a6a6a6] bg-[#f6f6f6] pr-14 pl-9 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 hover:border-[#6f9663] focus:border-brand-500 focus:bg-white focus:ring-2 focus:ring-brand-200" />
            <span className="pointer-events-none absolute top-1/2 right-2 hidden -translate-y-1/2 items-center gap-0.5 sm:flex"><span className="kbd">Ctrl</span><span className="kbd">K</span></span>
          </form>
        )}

        {creates.length > 0 && (
          <div className="relative">
            <button type="button" onClick={() => setMenu(menu === "create" ? null : "create")} aria-expanded={menu === "create"} className="btn-primary !h-9 !px-3">
              <Plus className="h-4 w-4" /><span className="hidden sm:inline">Create</span>
            </button>
            {menu === "create" && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setMenu(null)} aria-hidden />
                <div className="absolute right-0 z-50 mt-2 w-48 rounded-[2px] border border-[#9aa88a] bg-white p-1 shadow-lg animate-pop">
                  <div className="px-2.5 pt-1.5 pb-1 text-[11px] font-bold tracking-wider text-slate-500 uppercase">New record</div>
                  {creates.map((c) => (
                    <Link key={c.href} href={c.href} onClick={() => setMenu(null)} className="flex items-center gap-2.5 rounded-[2px] px-2.5 py-2 text-sm text-slate-700 hover:bg-brand-50">
                      <c.icon className="h-4 w-4 text-slate-400" /> {c.label}
                    </Link>
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        <div className="relative">
          <button type="button" onClick={() => setMenu(menu === "user" ? null : "user")} aria-expanded={menu === "user"} className="flex items-center gap-2 rounded-[2px] p-0.5 transition hover:bg-slate-100" aria-label="Account menu">
            <span className="flex h-8 w-8 items-center justify-center rounded-[2px] bg-brand-500 text-white"><User className="h-4 w-4" /></span>
          </button>
          {menu === "user" && (
            <>
              <div className="fixed inset-0 z-40" onClick={() => setMenu(null)} aria-hidden />
              <div className="absolute right-0 z-50 mt-2 w-60 rounded-[2px] border border-[#9aa88a] bg-white p-1 shadow-lg animate-pop">
                <div className="border-b border-[#e4e8de] px-3 py-2.5">
                  <div className="truncate text-sm font-bold text-slate-900">Account</div>
                  {email && <div className="truncate text-xs text-slate-500">{email}</div>}
                </div>
                {signIn ? (
                  <>
                    <button type="button" onClick={() => { setMenu(null); onChangePassword(); }} className="mt-1 flex w-full items-center gap-2.5 rounded-[2px] px-3 py-2 text-left text-sm text-slate-700 hover:bg-brand-50">
                      <KeyRound className="h-4 w-4 text-slate-400" /> Change password
                    </button>
                    <button type="button" onClick={onLogout} className="flex w-full items-center gap-2.5 rounded-[2px] px-3 py-2 text-left text-sm text-slate-700 hover:bg-brand-50">
                      <LogOut className="h-4 w-4 text-slate-400" /> Sign out
                    </button>
                  </>
                ) : (
                  <p className="px-3 py-2 text-xs text-slate-500">No sign-in is needed here.</p>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

export function RequireFeature({ feature, children }: { feature: string; children: ReactNode }) {
  const { hasFeature } = useAuth();
  if (!hasFeature(feature)) {
    return (
      <div className="card p-8 text-center">
        <Users className="mx-auto mb-3 h-8 w-8 text-slate-300" />
        <h2 className="text-lg font-bold">You don&apos;t have access to this area</h2>
        <p className="mt-1 text-sm text-slate-500">Ask an administrator to grant the “{feature}” permission.</p>
      </div>
    );
  }
  return <>{children}</>;
}
