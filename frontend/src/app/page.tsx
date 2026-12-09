// The public entry point forwards to the unified sign-in experience.
export const dynamic = "force-dynamic";

import { redirect } from "next/navigation";

import { getSessionUser, homeFor } from "@/lib/auth";

export default async function RootPage() {
  const user = await getSessionUser();
  redirect(user ? homeFor(user.role) : "/login");
}
