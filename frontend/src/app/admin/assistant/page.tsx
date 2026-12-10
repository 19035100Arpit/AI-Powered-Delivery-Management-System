// Admin assistant page (Phase 11): the chat UI with proposal confirm cards.
// Role-guarded by middleware + the admin layout (server-side re-check).
"use client";

import { ChatPanel } from "@/components/ChatPanel";
import { useToasts, Toasts } from "@/components/toast";
import { PageHeading } from "@/components/PageHeading";

export default function AssistantPage() {
  const { toasts, push, remove } = useToasts();

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeading
        eyebrow="Admin tools"
        title="AI operations assistant"
        description="Ask about current orders and agent workloads. Proposed changes require your confirmation."
      />
      <ChatPanel pushToast={push} role="admin" />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
