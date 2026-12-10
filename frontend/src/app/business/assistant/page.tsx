"use client";

import { ChatPanel } from "@/components/ChatPanel";
import { PageHeading } from "@/components/PageHeading";
import { Toasts, useToasts } from "@/components/toast";

export default function BusinessAssistantPage() {
  const { toasts, push, remove } = useToasts();

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeading
        eyebrow="Business tools"
        title="AI assistant"
        description="Ask questions about your orders and delivery performance."
      />
      <ChatPanel pushToast={push} role="business" />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
