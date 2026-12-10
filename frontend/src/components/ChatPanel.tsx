// ChatPanel — the assistant conversation UI (Phase 11): transcript with
// proposal cards, a send box, and a loading indicator. Errors from useChat
// render as a friendly line in the chat, never a crash.
"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ActionConfirmCard } from "@/components/ActionConfirmCard";
import { useChat } from "@/hooks/useChat";
import { Toast } from "@/components/toast";
import { Icon } from "@/components/Icon";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

const MARKDOWN_COMPONENTS: Components = {
  h1: ({ children }) => <h1 className="mb-2 mt-3 text-base font-semibold text-slate-900">{children}</h1>,
  h2: ({ children }) => <h2 className="mb-2 mt-3 text-sm font-semibold text-slate-900">{children}</h2>,
  h3: ({ children }) => <h3 className="mb-1 mt-2 text-sm font-semibold text-slate-900">{children}</h3>,
  p: ({ children }) => <p className="my-1.5 first:mt-0 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc space-y-1 pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal space-y-1 pl-5">{children}</ol>,
  li: ({ children }) => <li className="pl-0.5">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 border-slate-300 pl-3 text-slate-500">
      {children}
    </blockquote>
  ),
  table: ({ children }) => (
    <div className="my-3 max-w-full overflow-x-auto rounded-lg border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
        {children}
      </table>
    </div>
  ),
  th: ({ children }) => (
    <th className="whitespace-nowrap bg-slate-50 px-3 py-2 font-semibold text-slate-700">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="whitespace-nowrap border-t border-slate-100 px-3 py-2 text-slate-600">
      {children}
    </td>
  ),
  code: ({ children }) => (
    <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.9em] text-slate-800">
      {children}
    </code>
  ),
};

function normalizeEscapedMarkdown(content: string) {
  return content
    .replace(/\\\*\\\*([^*\n]+?)\\\*\\\*/g, "**$1**")
    .replace(/\\__([^_\n]+?)\\__/g, "__$1__")
    .replace(/\\\*([^*\n]+?)\\\*/g, "*$1*")
    .replace(/\\_([^_\n]+?)\\_/g, "_$1_")
    .replace(/\\~\\~([^~\n]+?)\\~\\~/g, "~~$1~~");
}

const SUGGESTIONS = [
  "How many orders are pending right now?",
  "Which orders are at risk of missing their ETA?",
  "Show me the agent workloads",
];

export function ChatPanel({
  pushToast,
  canPropose = false,
}: {
  pushToast: (kind: Toast["kind"], message: string) => void;
  canPropose?: boolean;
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
    <section className="flex h-[min(72vh,760px)] min-h-[480px] flex-col overflow-hidden rounded-3xl border border-slate-200/80 bg-white shadow-[0_8px_32px_rgba(15,23,42,0.06)]">
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4 sm:px-6">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-500 text-white shadow-sm shadow-orange-200">
            <Icon name="assistant" size={20} />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Operations assistant</h2>
            <p className="mt-0.5 text-[11px] text-slate-500">Order and agent insights</p>
          </div>
        </div>
        <span className="rounded-full border border-slate-200 px-2.5 py-1 text-[10px] font-semibold text-slate-500">
          AI assistant
        </span>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto bg-[#fbfbfa] p-4 sm:p-6">
        {messages.length === 0 && !loading && (
          <div className="mx-auto mt-8 max-w-xl text-center">
            <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-50 text-orange-600">
              <Icon name="assistant" size={22} />
            </span>
            <p className="mt-4 text-sm font-semibold text-slate-900">How can I help with today’s operations?</p>
            <p className="mt-1.5 text-xs leading-5 text-slate-500">
              {canPropose
                ? "Ask about orders, delays or agent workloads. To move an order or change a priority, the assistant proposes an action you confirm here."
                : "Ask about your orders, deliveries or workload. Answers are limited to data this account is authorized to access."}
            </p>
            <div className="mt-5 grid gap-2 sm:grid-cols-3">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="rounded-xl border border-slate-200 bg-white px-3 py-3 text-left text-xs leading-5 text-slate-600 shadow-sm transition hover:border-orange-200 hover:bg-orange-50/50 hover:text-slate-900"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`flex gap-3 ${m.role === "user" ? "flex-row-reverse" : "flex-row"}`}>
            <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${
              m.role === "user" ? "bg-slate-200 text-slate-700" : "bg-orange-500 text-white"
            }`}>
              {m.role === "user" ? "YOU" : <Icon name="assistant" size={15} />}
            </span>
            <div className={`min-w-0 max-w-[min(88%,620px)] ${m.role === "user" ? "text-right" : ""}`}>
              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                {m.role === "user" ? "You" : "Assistant"}
              </p>
              <div className={`rounded-2xl px-4 py-3 text-sm leading-6 ${
                m.role === "user"
                  ? "whitespace-pre-wrap rounded-tr-md bg-slate-900 text-white"
                  : "rounded-tl-md border border-slate-200/80 bg-white text-slate-700 shadow-sm"
              }`}>
                {m.role === "assistant" ? (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm, remarkBreaks]}
                    components={MARKDOWN_COMPONENTS}
                  >
                    {normalizeEscapedMarkdown(m.content)}
                  </ReactMarkdown>
                ) : (
                  m.content
                )}
              </div>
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
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-orange-500 text-white">
              <Icon name="assistant" size={15} />
            </span>
            <div className="rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-xs text-slate-500 shadow-sm">
              Thinking through the request…
            </div>
          </div>
        )}

        {error && (
          <div role="alert" className="ml-11 max-w-[80%] rounded-xl border border-rose-100 bg-rose-50 px-4 py-3 text-xs leading-5 text-rose-700">
            {error}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={submit} className="border-t border-slate-100 bg-white p-3 sm:p-4">
        <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-1.5 focus-within:border-orange-300 focus-within:ring-4 focus-within:ring-orange-100">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={loading ? "Waiting for the assistant…" : "Ask about orders, delays, or agent workloads"}
            disabled={loading}
            aria-label="Message the operations assistant"
            className="min-w-0 flex-1 bg-transparent px-3 py-2 text-sm text-slate-800 outline-none placeholder:text-slate-400 disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={loading || !draft.trim()}
            aria-label="Send message"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-500 text-white transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <Icon name="arrow-right" size={18} />
          </button>
        </div>
        <p className="mt-2 text-center text-[10px] text-slate-400">
          {canPropose
            ? "Review and confirm proposed changes before they are applied."
            : "Your assistant can only access records authorized for this account."}
        </p>
      </form>
    </section>
  );
}
