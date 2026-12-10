"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import type { Role } from "@/lib/types";
import { Icon, type IconName } from "@/components/Icon";
import { apiPost } from "@/lib/api";

type NavigationItem = {
  href: string;
  label: string;
  icon: IconName;
};

const NAVIGATION: Record<Role, NavigationItem[]> = {
  admin: [
    { href: "/admin", label: "Overview", icon: "overview" },
    { href: "/admin/orders", label: "Orders", icon: "orders" },
    { href: "/admin/agents", label: "Agents & businesses", icon: "agents" },
    { href: "/admin/assistant", label: "AI assistant", icon: "assistant" },
  ],
  business: [
    { href: "/business", label: "My orders", icon: "orders" },
    { href: "/business/new", label: "Create order", icon: "plus" },
    { href: "/business/assistant", label: "AI assistant", icon: "assistant" },
  ],
  agent: [
    { href: "/agent", label: "My deliveries", icon: "truck" },
    { href: "/agent/assistant", label: "AI assistant", icon: "assistant" },
  ],
};

const ROLE_LABEL: Record<Role, string> = {
  admin: "Administrator",
  business: "Business account",
  agent: "Delivery agent",
};

export function DashboardShell({
  role,
  userName,
  children,
}: {
  role: Role;
  userName: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const profileRef = useRef<HTMLDivElement>(null);
  const items = NAVIGATION[role];
  const currentPage =
    [...items]
      .sort((a, b) => b.href.length - a.href.length)
      .find((item) => pathname === item.href || pathname.startsWith(`${item.href}/`))
      ?.label ?? ROLE_LABEL[role];

  useEffect(() => {
    if (!profileOpen) return;

    function handlePointerDown(event: PointerEvent) {
      if (event.target instanceof Node && !profileRef.current?.contains(event.target)) {
        setProfileOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setProfileOpen(false);
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [profileOpen]);

  async function handleSignOut() {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await apiPost<{ status: string }>("/auth/logout");
      window.location.replace("/");
    } catch (error) {
      setSignOutError(error instanceof Error ? error.message : "Could not sign out. Please try again.");
      setSigningOut(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#f6f7f8] text-slate-900">
      {mobileOpen && (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-40 bg-slate-950/40 md:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[270px] flex-col border-r border-slate-200 bg-white transition-transform duration-200 md:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-[76px] items-center justify-between border-b border-slate-100 px-6">
          <Link
            href={role === "admin" ? "/admin" : role === "business" ? "/business" : "/agent"}
            className="flex items-center gap-3"
            onClick={() => setMobileOpen(false)}
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-500 text-white shadow-sm shadow-orange-200">
              <Icon name="orders" size={21} />
            </span>
            <span>
              <span className="block text-sm font-bold tracking-tight text-slate-900">
                DeliveryOS
              </span>
              <span className="mt-0.5 block text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
                Operations
              </span>
            </span>
          </Link>
          <button
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 md:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close menu"
          >
            <Icon name="close" size={18} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 px-4 py-6" aria-label="Main navigation">
          <p className="px-3 pb-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
            Workspace
          </p>
          {items.map((item) => {
            const active =
              pathname === item.href ||
              (item.href !== `/${role}` && pathname.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                aria-current={active ? "page" : undefined}
                className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-orange-50 text-orange-700"
                    : "text-slate-500 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <Icon
                  name={item.icon}
                  size={18}
                  className={active ? "text-orange-600" : "text-slate-400 group-hover:text-slate-600"}
                />
                <span>{item.label}</span>
                {active && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-orange-500" />}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-4">
          <div className="flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">
              {userName.trim().slice(0, 1).toUpperCase() || "U"}
            </span>
            <span className="min-w-0">
              <span className="block truncate text-xs font-semibold text-slate-800">{userName}</span>
              <span className="mt-0.5 block text-[11px] text-slate-500">{ROLE_LABEL[role]}</span>
            </span>
          </div>
        </div>
      </aside>

      <div className="min-h-screen md:pl-[270px]">
        <header className="sticky top-0 z-30 flex h-[76px] items-center justify-between border-b border-slate-200/80 bg-white/95 px-4 backdrop-blur sm:px-7 lg:px-10">
          <div className="flex min-w-0 items-center gap-3">
            <button
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 md:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Icon name="menu" size={18} />
            </button>
            <p className="truncate text-xs font-medium text-slate-500">
              <span className="hidden sm:inline">{ROLE_LABEL[role]} <span className="px-1 text-slate-300">/</span> </span>
              {currentPage}
            </p>
          </div>
          <div className="relative" ref={profileRef}>
            <button
              type="button"
              onClick={() => setProfileOpen((open) => !open)}
              aria-haspopup="menu"
              aria-expanded={profileOpen}
              aria-label={`Account menu for ${userName}`}
              className="flex items-center gap-3 rounded-xl p-1.5 text-left transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-400"
            >
              <span className="hidden text-right sm:block">
                <span className="block text-xs font-semibold text-slate-800">{userName}</span>
                <span className="mt-0.5 block text-[10px] text-slate-400">{ROLE_LABEL[role]}</span>
              </span>
              <span className="flex h-9 w-9 items-center justify-center rounded-full border border-orange-100 bg-orange-50 text-xs font-semibold text-orange-700">
                {userName.trim().slice(0, 1).toUpperCase() || "U"}
              </span>
              <span
                aria-hidden="true"
                className={`mr-1 h-1.5 w-1.5 rotate-45 border-b border-r border-slate-400 transition-transform ${
                  profileOpen ? "-translate-y-0.5 rotate-[225deg]" : "-translate-y-0.5"
                }`}
              />
            </button>

            <div
              role="menu"
              aria-label="Profile menu"
              aria-hidden={!profileOpen}
              className={`absolute right-0 top-full z-50 mt-2 w-72 origin-top-right rounded-2xl border border-slate-200 bg-white p-2 shadow-[0_14px_40px_rgba(15,23,42,0.14)] transition-all duration-150 ease-out ${
                profileOpen
                  ? "visible translate-y-0 scale-100 opacity-100"
                  : "invisible pointer-events-none -translate-y-1 scale-95 opacity-0"
              }`}
            >
              <div className="flex items-center gap-3 rounded-xl bg-slate-50 px-3.5 py-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-orange-100 bg-orange-50 text-sm font-semibold text-orange-700">
                  {userName.trim().slice(0, 1).toUpperCase() || "U"}
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold text-slate-900">{userName}</span>
                  <span className="mt-0.5 block text-xs text-slate-500">{ROLE_LABEL[role]}</span>
                </span>
              </div>
              <div className="my-2 border-t border-slate-100" />
              {signOutError && (
                <p role="alert" className="mx-2 mb-2 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {signOutError}
                </p>
              )}
              <button
                type="button"
                role="menuitem"
                onClick={handleSignOut}
                disabled={signingOut}
                className="flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium text-rose-700 transition hover:bg-rose-50 disabled:cursor-wait disabled:opacity-60"
              >
                <Icon name="log-out" size={16} />
                {signingOut ? "Signing out..." : "Sign out"}
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1500px] px-4 py-6 sm:px-7 sm:py-8 lg:px-10">
          {children}
        </main>
      </div>
    </div>
  );
}
