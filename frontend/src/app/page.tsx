// Root page: redirects the logged-in user to their role dashboard.
import { redirect } from "next/navigation";

import { getSessionUser, homeFor } from "@/lib/auth";

export default async function RootPage() {
  const user = await getSessionUser();
  redirect(user ? homeFor(user.role) : "/login");
}
