// useChat — assistant conversation state + POST /ai/chat calls (Phase 11).
// Keeps the transcript in memory (multi-turn context sent as `history`),
// exposes send(), a loading flag, and per-card confirm/cancel handlers.
"use client";

import { useCallback, useRef, useState } from "react";
import { apiPost } from "@/lib/api";
import { ChatMessage, ChatResponse } from "@/lib/types";

const CHAT_REQUEST_TIMEOUT_MS = 60_000;

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sendingRef = useRef(false);

  // Update one card's status/result (used after confirm/cancel resolves).
  const updateCard = useCallback((id: number, patch: Partial<ChatMessage["action"]>) => {
    setMessages((msgs) =>
      msgs.map((m) =>
        m.action && m.action.id === id ? { ...m, action: { ...m.action, ...patch } } : m
      )
    );
  }, []);

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || sendingRef.current) return;

      sendingRef.current = true;
      setError(null);
      setLoading(true);
      const controller = new AbortController();
      const timeoutId = setTimeout(
        () => controller.abort(),
        CHAT_REQUEST_TIMEOUT_MS,
      );
      // Optimistically append the user's turn.
      const history = messages
        .slice(-20)
        .map((m) => ({ role: m.role, content: m.content }));
      setMessages((msgs) => [...msgs, { role: "user", content: trimmed }]);

      try {
        const resp = await apiPost<ChatResponse>("/ai/chat", {
          message: trimmed,
          history,
        }, undefined, controller.signal);
        setMessages((msgs) => [
          ...msgs,
          {
            role: "assistant",
            content: resp.reply,
            // One card per chat turn that carried a proposal.
            action: resp.pending_action,
          },
        ]);
      } catch (e) {
        // Errors surface as a friendly line in the chat, not a crash.
        const message =
          e instanceof Error ? e.message : "The assistant is unavailable right now.";
        setError(message);
      } finally {
        clearTimeout(timeoutId);
        sendingRef.current = false;
        setLoading(false);
      }
    },
    [messages]
  );

  const confirmAction = useCallback(
    async (id: number) => {
      try {
        const resp = await apiPost<{ id: number; status: string; result: string }>(
          `/ai/actions/${id}/confirm`
        );
        updateCard(id, { status: "CONFIRMED", result: resp.result });
        return { ok: true, result: resp.result };
      } catch (e) {
        const message = e instanceof Error ? e.message : "Confirm failed";
        // Backend marked FAILED (state changed since proposal) or refused —
        // reflect that on the card and surface the reason.
        updateCard(id, { status: "FAILED", result: message });
        return { ok: false, result: message };
      }
    },
    [updateCard]
  );

  const cancelAction = useCallback(
    async (id: number) => {
      try {
        await apiPost<{ id: number; status: string }>(`/ai/actions/${id}/cancel`);
        updateCard(id, { status: "CANCELLED", result: "Cancelled by you" });
        return { ok: true, result: "Cancelled" };
      } catch (e) {
        const message = e instanceof Error ? e.message : "Cancel failed";
        updateCard(id, { status: "FAILED", result: message });
        return { ok: false, result: message };
      }
    },
    [updateCard]
  );

  return { messages, loading, error, send, confirmAction, cancelAction };
}
