"use client";

// Login page: email + password, redirect by role on success.
// Error messages from the backend (e.g. "Invalid email or password") are
// shown inline; submit button is disabled while the request is in flight.
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import Link from "next/link";

import { apiPost } from "@/lib/api";
import { homeFor } from "@/lib/role-home";
import type { Role, User } from "@/lib/types";
import { Icon } from "@/components/Icon";

const ROLE_TITLE: Record<Role, string> = {
  admin: "Administrator",
  business: "Business",
  agent: "Delivery Agent",
};

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#f8f8f7]" />}>
      <LoginForm />
    </Suspense>
  );
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const roleParam = searchParams.get("role");
  const selectedRole: Role | null =
    roleParam === "admin" || roleParam === "business" || roleParam === "agent"
      ? roleParam
      : null;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await apiPost<User>("/auth/login", { email, password });
      router.push(homeFor(user.role));
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-white lg:grid lg:grid-cols-[1.05fr_0.95fr]">
      <section className="relative hidden min-h-screen overflow-hidden bg-slate-950 px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-16">
        <div className="absolute -right-32 -top-32 h-[440px] w-[440px] rounded-full border border-white/10" />
        <div className="absolute -right-12 -top-12 h-[280px] w-[280px] rounded-full border border-white/10" />
        <div className="absolute -bottom-48 -left-20 h-[480px] w-[480px] rounded-full bg-orange-500/10 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-500 text-white">
            <Icon name="orders" size={22} />
          </span>
          <span>
            <span className="block text-sm font-semibold">DeliveryOS</span>
            <span className="mt-0.5 block text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
              Operations platform
            </span>
          </span>
        </div>

        <div className="relative max-w-xl pb-8">
          <span className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-orange-200">
            <span className="h-1.5 w-1.5 rounded-full bg-orange-400" />
            Delivery management
          </span>
          <h1 className="text-4xl font-semibold leading-[1.12] tracking-tight xl:text-5xl">
            Every delivery,
            <span className="block text-orange-400">in motion.</span>
          </h1>
          <p className="mt-5 max-w-md text-sm leading-6 text-slate-400">
            A clear view of orders, teams, and delivery operations—built for the people moving work forward.
          </p>

          <div className="mt-12 grid max-w-md grid-cols-2 gap-3">
            <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
              <Icon name="orders" size={18} className="text-orange-400" />
              <p className="mt-3 text-xs font-medium text-slate-200">Order visibility</p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
              <Icon name="agents" size={18} className="text-orange-400" />
              <p className="mt-3 text-xs font-medium text-slate-200">Connected teams</p>
            </div>
          </div>
        </div>
        <p className="relative text-[10px] text-slate-500">Secure access for administrators, businesses, and delivery agents.</p>
      </section>

      <section className="flex min-h-screen items-center justify-center bg-[#f8f8f7] px-5 py-10 sm:px-8">
        <div className="w-full max-w-[410px]">
          <div className="mb-9 flex items-center gap-3 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-500 text-white">
              <Icon name="orders" size={20} />
            </span>
            <span className="text-sm font-bold text-slate-900">DeliveryOS</span>
          </div>

          <div className="rounded-3xl border border-slate-200/80 bg-white p-6 shadow-[0_14px_50px_rgba(15,23,42,0.07)] sm:p-9">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-600">
              <Icon name="agents" size={20} />
            </span>
            <p className="mt-6 text-[10px] font-bold uppercase tracking-[0.17em] text-orange-600">Welcome back</p>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">
              {selectedRole ? `${ROLE_TITLE[selectedRole]} sign in` : "Sign in to continue"}
            </h2>
            <p className="mt-2 text-sm text-slate-500">Access your delivery workspace.</p>

            <form onSubmit={handleSubmit} className="mt-7 space-y-5">
              <div>
                <label htmlFor="email" className="block text-xs font-semibold text-slate-700">
                  Email address
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                  placeholder="name@company.com"
                  autoComplete="email"
                />
              </div>
              <div>
                <label htmlFor="password" className="block text-xs font-semibold text-slate-700">
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                  placeholder="Enter your password"
                  autoComplete="current-password"
                />
              </div>

              {error && (
                <p role="alert" className="rounded-xl border border-rose-100 bg-rose-50 px-3.5 py-3 text-xs leading-5 text-rose-700">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-orange-500 px-4 text-sm font-semibold text-white shadow-sm shadow-orange-200 transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? "Signing in…" : "Sign in"}
                {!submitting && <Icon name="arrow-right" size={16} />}
              </button>
            </form>
            <p className="mt-6 text-center text-[11px] text-slate-400">
              Your session is protected with secure, cookie-based authentication.
            </p>
          </div>
          <p className="mt-5 text-center text-xs">
            <Link href="/" className="font-medium text-slate-500 transition hover:text-orange-700">
              Choose a different workspace
            </Link>
          </p>
          <p className="mt-5 text-center text-[10px] text-slate-400">DeliveryOS · Operations workspace</p>
        </div>
      </section>
    </div>
  );
}
