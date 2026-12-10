"use client";

import { ChatPanel } from "@/components/ChatPanel";
import { PageHeading } from "@/components/PageHeading";
import { Toasts, useToasts } from "@/components/toast";

export default function AgentAssistantPage() {
  const { toasts, push, remove } = useToasts();

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeading
        eyebrow="Agent tools"
        title="AI assistant"
        description="Ask questions about your assigned deliveries and workload."
      />
      <ChatPanel pushToast={push} role="agent" />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
