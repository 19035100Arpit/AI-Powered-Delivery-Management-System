// ChatPanel — the assistant conversation UI (Phase 11): transcript with
// proposal cards, a send box, and a loading indicator. Errors from useChat
// render as a friendly line in the chat, never a crash.
"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { ActionConfirmCard } from "@/components/ActionConfirmCard";
import { useChat } from "@/hooks/useChat";
import { Toast } from "@/components/toast";

const SUGGESTIONS = [
  "How many orders are pending right now?",
  "Which orders are at risk of missing their ETA?",
  "Show me the agent workloads",
];

export function ChatPanel({
  pushToast,
}: {
  pushToast: (kind: Toast["kind"], message: string) => void;
}) {
  const { messages, loading, error, send, confirmAction, cancelAction } = useChat();
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  // Keep the newest message in view.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const text = draft;
    setDraft("");
    await send(text);
  }

  async function handleConfirm(id: number) {
    const res = await confirmAction(id);
    if (res.ok) pushToast("success", res.result);
    else pushToast("error", res.result);
  }

  async function handleCancel(id: number) {
    const res = await cancelAction(id);
    if (res.ok) pushToast("info", "Proposal cancelled — nothing was changed");
    else pushToast("error", res.result);
  }

  return (
    <div className="flex h-[calc(100vh-140px)] flex-col rounded-lg border bg-white">
      {/* Transcript */}
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 && !loading && (
          <div className="mt-10 text-center text-sm text-gray-500">
            <p className="font-medium text-gray-700">Operations assistant</p>
            <p className="mt-1">
              Ask about orders, delays or agent workloads. To move an order or change
              a priority, the assistant proposes an action you confirm here.
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="rounded-full border border-gray-300 px-3 py-1 text-xs text-gray-600 hover:bg-gray-50"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div
            key={i}
            className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[80%] whitespace-pre-wrap rounded-lg px-3 py-2 text-sm ${
                m.role === "user"
                  ? "bg-blue-600 text-white"
                  : "bg-gray-100 text-gray-800"
              }`}
            >
              {m.content}
              {/* Proposal card rides along on the assistant turn that raised it */}
              {m.action && (
                <ActionConfirmCard
                  action={m.action}
                  onConfirm={() => handleConfirm(m.action!.id)}
                  onCancel={() => handleCancel(m.action!.id)}
                />
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex justify-start">
            <div className="rounded-lg bg-gray-100 px-3 py-2 text-sm text-gray-500">
              Assistant is thinking…
            </div>
          </div>
        )}

        {error && (
          <div className="flex justify-start">
            <div className="max-w-[80%] rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {error}
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Send box */}
      <form onSubmit={submit} className="flex gap-2 border-t p-3">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={loading ? "Waiting for the assistant…" : "Ask about orders, delays, agents…"}
          disabled={loading}
          className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none disabled:bg-gray-50"
        />
        <button
          type="submit"
          disabled={loading || !draft.trim()}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </div>
  );
}
