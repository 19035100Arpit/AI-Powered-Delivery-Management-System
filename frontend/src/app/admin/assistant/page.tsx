// Admin assistant page (Phase 11): the chat UI with proposal confirm cards.
// Role-guarded by middleware + the admin layout (server-side re-check).
"use client";

import { ChatPanel } from "@/components/ChatPanel";
import { useToasts, Toasts } from "@/components/toast";

export default function AssistantPage() {
  const { toasts, push, remove } = useToasts();

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="mb-4 text-xl font-semibold">AI Assistant</h1>
      <ChatPanel pushToast={push} />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
