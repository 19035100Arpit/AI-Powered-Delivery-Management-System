"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Icon, type IconName } from "@/components/Icon";
import { apiPost } from "@/lib/api";
import { homeFor } from "@/lib/role-home";
import type { Role, User } from "@/lib/types";

const ROLE_OPTIONS: { role: Role; label: string; icon: IconName }[] = [
  { role: "admin", label: "Administrator", icon: "shield" },
  { role: "business", label: "Business", icon: "store" },
  { role: "agent", label: "Delivery Agent", icon: "truck" },
];

const ROLE_COPY: Record<Role, { title: string; description: string }> = {
  admin: {
    title: "Administrator Sign In",
    description: "Access your delivery operations dashboard.",
  },
  business: {
    title: "Business Sign In",
    description: "Create and manage your delivery orders.",
  },
  agent: {
    title: "Delivery Agent Sign In",
    description: "Access and manage your assigned deliveries.",
  },
};

const ROLE_NAMES: Record<Role, string> = {
  admin: "Administrator",
  business: "Business",
  agent: "Delivery Agent",
};

export default function LoginPage() {
  const router = useRouter();
  const [selectedRole, setSelectedRole] = useState<Role>("admin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const user = await apiPost<User>("/auth/login", { email, password });
      if (user.role !== selectedRole) {
        const mismatch =
          `These credentials belong to ${ROLE_NAMES[user.role]}. ` +
          `Select ${ROLE_NAMES[user.role]} to continue.`;

        try {
          await apiPost<{ status: string }>("/auth/logout");
          setError(mismatch);
        } catch (logoutError) {
          const detail =
            logoutError instanceof Error
              ? logoutError.message
              : "The session could not be cleared.";
          setError(`${mismatch} Sign out failed: ${detail}`);
        }

        setSubmitting(false);
        return;
      }

      router.push(homeFor(user.role));
      router.refresh();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Login failed");
      setSubmitting(false);
    }
  }

  const roleCopy = ROLE_COPY[selectedRole];

  return (
    <main className="min-h-screen bg-[#f7f8fa] lg:grid lg:grid-cols-[42%_58%]">
      <section className="relative isolate flex min-h-[570px] flex-col overflow-hidden bg-[#101a2b] px-5 py-7 text-white sm:px-8 lg:min-h-screen lg:px-10 lg:py-9 xl:px-14">
        <div className="pointer-events-none absolute -right-36 -top-32 -z-10 h-[430px] w-[430px] rounded-full border border-white/[0.07]" />
        <div className="pointer-events-none absolute -right-20 -top-16 -z-10 h-[300px] w-[300px] rounded-full border border-white/[0.07]" />
        <div className="pointer-events-none absolute -bottom-40 -left-40 -z-10 h-[500px] w-[500px] rounded-full bg-orange-500/[0.09] blur-3xl" />

        <header className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-500 shadow-lg shadow-orange-950/30">
            <Icon name="orders" size={23} />
          </span>
          <span>
            <span className="block text-sm font-bold tracking-tight">DeliveryOS</span>
            <span className="mt-0.5 block text-[9px] font-semibold uppercase tracking-[0.2em] text-slate-400">
              Operations platform
            </span>
          </span>
        </header>

        <div className="mt-12 sm:mt-14 lg:my-auto lg:py-10">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-[9px] font-bold uppercase tracking-[0.16em] text-orange-200">
            <span className="h-1.5 w-1.5 rounded-full bg-orange-400" />
            Delivery management
          </span>
          <h1 className="mt-5 text-4xl font-semibold leading-[1.08] tracking-tight sm:text-5xl xl:text-[3.4rem]">
            Every delivery,
            <span className="block text-orange-400">in motion.</span>
          </h1>
          <p className="mt-4 max-w-md text-sm leading-6 text-slate-400">
            A clear view of orders, teams, and delivery operations—built for the
            people moving work forward.
          </p>

          <div className="mt-7 grid grid-cols-3 gap-2 sm:mt-8 sm:gap-3">
            {[
              { icon: "orders" as const, label: "Order visibility" },
              { icon: "agents" as const, label: "Connected teams" },
              { icon: "truck" as const, label: "Faster deliveries" },
            ].map((feature) => (
              <div
                key={feature.label}
                className="min-w-0 rounded-xl border border-white/[0.08] bg-white/[0.04] px-2.5 py-3 sm:px-3.5"
              >
                <Icon
                  name={feature.icon}
                  size={17}
                  className="text-orange-400"
                />
                <p className="mt-2 text-[10px] font-medium leading-4 text-slate-200 sm:text-[11px]">
                  {feature.label}
                </p>
              </div>
            ))}
          </div>

          <DeliveryIllustration />
        </div>

        <p className="mt-5 text-[9px] text-slate-500 lg:mt-0">
          Secure access for administrators, businesses, and delivery agents.
        </p>
      </section>

      <section className="flex min-h-[650px] items-center justify-center px-4 py-10 sm:px-8 sm:py-14 lg:min-h-screen lg:px-10 xl:px-14">
        <div className="w-full max-w-[500px]">
          <div className="rounded-[26px] border border-slate-200/80 bg-white p-5 shadow-[0_20px_65px_rgba(15,23,42,0.08)] sm:p-8 lg:p-9">
            <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-orange-600">
              Welcome back
            </p>
            <h2 className="mt-2 text-[26px] font-semibold tracking-tight text-slate-950 sm:text-3xl">
              Sign in to DeliveryOS
            </h2>
            <p className="mt-2 text-sm leading-5 text-slate-500">
              Choose your role and access your delivery workspace.
            </p>

            <div
              className="mt-6 grid grid-cols-3 gap-2 sm:gap-3"
              role="group"
              aria-label="Choose your account role"
            >
              {ROLE_OPTIONS.map((option) => {
                const selected = selectedRole === option.role;
                return (
                  <button
                    key={option.role}
                    type="button"
                    aria-pressed={selected}
                    disabled={submitting}
                    onClick={() => {
                      setSelectedRole(option.role);
                      setError(null);
                    }}
                    className={`flex min-h-[82px] min-w-0 flex-col items-center justify-center gap-2 rounded-xl border px-1.5 py-3 text-center transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 sm:min-h-[90px] sm:px-3 ${
                      selected
                        ? "border-orange-400 bg-orange-50 text-orange-800 shadow-[0_0_0_1px_rgba(251,146,60,0.12)]"
                        : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    <Icon
                      name={option.icon}
                      size={19}
                      className={selected ? "text-orange-600" : "text-slate-400"}
                    />
                    <span className="text-[10px] font-semibold leading-4 sm:text-xs">
                      {option.label}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="mb-5 mt-6 border-t border-slate-100 pt-5">
              <h3 className="text-base font-semibold text-slate-900">
                {roleCopy.title}
              </h3>
              <p className="mt-1 text-xs leading-5 text-slate-500">
                {roleCopy.description}
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="email"
                  className="block text-xs font-semibold text-slate-700"
                >
                  Email address
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                  placeholder="name@company.com"
                  autoComplete="email"
                />
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="block text-xs font-semibold text-slate-700"
                >
                  Password
                </label>
                <div className="relative mt-2">
                  <input
                    id="password"
                    type={passwordVisible ? "text" : "password"}
                    required
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    className="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 pr-12 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                    placeholder="Enter your password"
                    autoComplete="current-password"
                  />
                  <button
                    type="button"
                    aria-label={passwordVisible ? "Hide password" : "Show password"}
                    aria-pressed={passwordVisible}
                    onClick={() => setPasswordVisible((visible) => !visible)}
                    className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-xl text-slate-400 transition hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-orange-400"
                  >
                    <Icon
                      name={passwordVisible ? "eye-off" : "eye"}
                      size={18}
                    />
                  </button>
                </div>
              </div>

              {error && (
                <p
                  role="alert"
                  className="rounded-xl border border-rose-100 bg-rose-50 px-3.5 py-3 text-xs leading-5 text-rose-700"
                >
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-orange-500 px-4 text-sm font-semibold text-white shadow-sm shadow-orange-200 transition hover:bg-orange-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? "Signing in..." : "Sign in"}
                {!submitting && <Icon name="arrow-right" size={16} />}
              </button>
            </form>

            <p className="mt-5 text-center text-[10px] leading-5 text-slate-400">
              Your session is protected with secure, cookie-based authentication.
            </p>
          </div>
          <p className="mt-5 text-center text-[10px] text-slate-400">
            DeliveryOS · Operations workspace
          </p>
        </div>
      </section>
    </main>
  );
}

function DeliveryIllustration() {
  return (
    <div className="mt-6 overflow-hidden rounded-2xl border border-white/[0.08] bg-[#0c1524]/60 sm:mt-7">
      <svg
        viewBox="0 0 640 220"
        role="img"
        aria-label="Delivery van traveling through a city along a marked route"
        className="h-auto w-full"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#18263b" />
            <stop offset="1" stopColor="#101a2b" />
          </linearGradient>
          <linearGradient id="van" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ff9a5c" />
            <stop offset="1" stopColor="#ed6a32" />
          </linearGradient>
        </defs>
        <rect width="640" height="220" fill="url(#sky)" />
        <circle cx="504" cy="50" r="52" fill="#ed6a32" opacity=".06" />
        <path d="M0 166h640v54H0z" fill="#0b1422" />
        <path d="M0 169h640" stroke="#304058" strokeWidth="2" />
        <g fill="#23334a">
          <path d="M34 88h48v81H34zM40 74h36v14H40z" />
          <path d="M98 108h48v61H98zM105 94h34v14h-34z" />
          <path d="M497 86h46v83h-46zM503 72h34v14h-34z" />
          <path d="M558 105h48v64h-48zM565 91h34v14h-34z" />
        </g>
        <g fill="#f3a45e" opacity=".48">
          <path d="M44 98h5v7h-5zm13 0h5v7h-5zm13 0h5v7h-5zM44 115h5v7h-5zm13 0h5v7h-5zm13 0h5v7h-5z" />
          <path d="M109 119h5v7h-5zm13 0h5v7h-5zm-13 16h5v7h-5zm13 0h5v7h-5z" />
          <path d="M508 98h5v7h-5zm13 0h5v7h-5zm13 0h5v7h-5zm-26 17h5v7h-5zm13 0h5v7h-5zm13 0h5v7h-5z" />
          <path d="M569 118h5v7h-5zm13 0h5v7h-5zm-13 17h5v7h-5zm13 0h5v7h-5z" />
        </g>
        <path
          d="M70 167c63-46 121-49 186-8s120 39 180-6 97-45 143-24"
          fill="none"
          stroke="#f08a50"
          strokeDasharray="5 8"
          strokeLinecap="round"
          strokeWidth="2"
          opacity=".8"
        />
        <g>
          <path d="M116 132c0-10 8-18 18-18s18 8 18 18c0 12-18 29-18 29s-18-17-18-29Z" fill="#ed6a32" />
          <circle cx="134" cy="132" r="5" fill="#fff1e8" />
          <path d="M511 121c0-9 7-16 16-16s16 7 16 16c0 11-16 26-16 26s-16-15-16-26Z" fill="#f4a261" />
          <circle cx="527" cy="121" r="4.5" fill="#fff1e8" />
        </g>
        <g transform="translate(258 112)">
          <path d="M8 14h83a9 9 0 0 1 9 9v32H2V22a8 8 0 0 1 6-8Z" fill="url(#van)" />
          <path d="M65 14V2h17l16 16H65Z" fill="#ffd7bd" />
          <path d="M70 6h10l10 10H70V6Z" fill="#25364d" />
          <path d="M15 27h31v13H15z" fill="#fff2e9" opacity=".93" />
          <path d="m22 34 8-4 8 4-8 4-8-4Z" fill="#ed6a32" />
          <circle cx="24" cy="57" r="9" fill="#0b1422" />
          <circle cx="24" cy="57" r="4" fill="#9aa7b8" />
          <circle cx="81" cy="57" r="9" fill="#0b1422" />
          <circle cx="81" cy="57" r="4" fill="#9aa7b8" />
        </g>
        <path d="M188 191h264" stroke="#425169" strokeDasharray="18 17" strokeLinecap="round" strokeWidth="2" />
      </svg>
    </div>
  );
}
