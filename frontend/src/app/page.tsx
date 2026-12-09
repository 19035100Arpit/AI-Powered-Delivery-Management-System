// The public entry point shows role-specific paths into the existing login flow.
export const dynamic = "force-dynamic";

import Link from "next/link";
import { redirect } from "next/navigation";

import { getSessionUser, homeFor } from "@/lib/auth";
import { Icon, type IconName } from "@/components/Icon";
import type { Role } from "@/lib/types";

const LOGIN_OPTIONS: { role: Role; label: string; description: string; icon: IconName }[] = [
  {
    role: "admin",
    label: "Administrator",
    description: "Manage delivery operations, teams, and orders.",
    icon: "overview",
  },
  {
    role: "business",
    label: "Business",
    description: "Create and track your business deliveries.",
    icon: "orders",
  },
  {
    role: "agent",
    label: "Delivery Agent",
    description: "View and manage your assigned deliveries.",
    icon: "truck",
  },
];

export default async function RootPage() {
  const user = await getSessionUser();
  if (user) redirect(homeFor(user.role));

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f6f7f8] px-5 py-12">
      <div className="w-full max-w-4xl">
        <header className="mb-12 flex items-center justify-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-500 text-white shadow-sm shadow-orange-200">
            <Icon name="orders" size={22} />
          </span>
          <span>
            <span className="block text-base font-bold tracking-tight text-slate-900">DeliveryOS</span>
            <span className="mt-0.5 block text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
              Operations platform
            </span>
          </span>
        </header>

        <section className="text-center">
          <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-orange-600">
            Delivery management
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">
            Welcome to DeliveryOS
          </h1>
          <p className="mx-auto mt-3 max-w-lg text-sm leading-6 text-slate-500">
            Choose your workspace to continue to secure sign in.
          </p>
        </section>

        <div className="mt-9 grid gap-4 md:grid-cols-3">
          {LOGIN_OPTIONS.map((option) => (
            <Link
              key={option.role}
              href={`/login?role=${option.role}`}
              className="group rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,23,42,0.035)] transition duration-150 hover:-translate-y-0.5 hover:border-orange-200 hover:shadow-[0_12px_30px_rgba(15,23,42,0.09)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-400"
            >
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-600 transition group-hover:bg-orange-500 group-hover:text-white">
                <Icon name={option.icon} size={20} />
              </span>
              <span className="mt-5 flex items-center justify-between">
                <span className="text-sm font-semibold text-slate-900">{option.label}</span>
                <Icon name="arrow-right" size={16} className="text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-orange-600" />
              </span>
              <span className="mt-2 block text-xs leading-5 text-slate-500">{option.description}</span>
            </Link>
          ))}
        </div>

        <p className="mt-8 text-center text-[11px] text-slate-400">
          Secure, cookie-based access for your delivery workspace.
        </p>
      </div>
    </main>
  );
}
