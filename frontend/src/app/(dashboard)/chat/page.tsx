"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bot,
  Cpu,
  MessageSquarePlus,
  SendHorizontal,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, chatApi, modelsApi, streamChatMessage } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type {
  ChatMessageItem,
  Conversation,
  ProviderStatus,
  UsageSummary,
} from "@/types/chat";

const STARTER_SYSTEM_PROMPTS = [
  {
    label: "Enterprise Assistant",
    prompt: "You are OmniMind AI, a concise, accurate enterprise assistant.",
  },
  {
    label: "Senior Software Engineer",
    prompt:
      "You are a senior software architect. Give structured, practical, security-minded technical answers.",
  },
  {
    label: "Data Analyst",
    prompt:
      "You are an enterprise data analyst. Focus on KPIs, statistical rigor, and actionable insights.",
  },
];

function dedupeById<T extends { id: string }>(items: T[]): T[] {
  const seen = new Set<string>();
  const result: T[] = [];
  for (const item of items) {
    if (seen.has(item.id)) continue;
    seen.add(item.id);
    result.push(item);
  }
  return result;
}

function upsertById<T extends { id: string }>(prev: T[], next: T): T[] {
  const idx = prev.findIndex((item) => item.id === next.id);
  if (idx === -1) return [...prev, next];
  const updated = prev.slice();
  updated[idx] = next;
  return updated;
}

export default function ChatPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [selectedProvider, setSelectedProvider] = useState("simulator");
  const [selectedModel, setSelectedModel] = useState("omnimind-sim-v1");

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  const [input, setInput] = useState("");
  const [systemPrompt, setSystemPrompt] = useState(STARTER_SYSTEM_PROMPTS[0].prompt);
  const [showPromptPanel, setShowPromptPanel] = useState(false);
  const [useGuardrails, setUseGuardrails] = useState(true);
  const [redactPii, setRedactPii] = useState(false);

  const [streaming, setStreaming] = useState(false);
  const [streamingBuffer, setStreamingBuffer] = useState("");
  const [error, setError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const skipNextFetchForConvRef = useRef<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, streamingBuffer, scrollToBottom]);

  useEffect(() => {
    (async () => {
      try {
        const list = await modelsApi.listProviders();
        setProviders(list);
        const firstAvailable = list.find((p) => p.available && p.models.length > 0);
        if (firstAvailable) {
          setSelectedProvider(firstAvailable.id);
          setSelectedModel(firstAvailable.models[0].id);
        }
      } catch {
        // leave simulator defaults
      }
    })();
  }, []);

  const loadWorkspaceChatData = useCallback(async () => {
    if (!activeWorkspace) {
      setConversations([]);
      setActiveConvId(null);
      setMessages([]);
      setUsage(null);
      return;
    }
    try {
      const [convs, usageData] = await Promise.all([
        chatApi.listConversations(activeWorkspace.id),
        chatApi.getUsage(activeWorkspace.id),
      ]);
      setConversations(convs);
      setUsage(usageData);
      setActiveConvId((prev) =>
        prev && convs.some((c) => c.id === prev) ? prev : convs[0]?.id || null
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load conversations.");
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadWorkspaceChatData();
  }, [loadWorkspaceChatData]);

  useEffect(() => {
    if (!activeConvId) {
      setMessages([]);
      return;
    }
    if (skipNextFetchForConvRef.current === activeConvId) {
      skipNextFetchForConvRef.current = null;
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const detail = await chatApi.getConversation(activeConvId);
        if (cancelled) return;
        setMessages(dedupeById(detail.messages));
        setSelectedProvider(detail.provider);
        setSelectedModel(detail.model);
        if (detail.system_prompt) setSystemPrompt(detail.system_prompt);
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Failed to load conversation.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeConvId]);

  const currentProvider = providers.find((p) => p.id === selectedProvider);
  const availableModels = currentProvider?.models || [];

  const handleProviderChange = (providerId: string) => {
    setSelectedProvider(providerId);
    const p = providers.find((item) => item.id === providerId);
    if (p && p.models.length > 0) {
      setSelectedModel(p.models[0].id);
    }
  };

  const handleNewConversation = async (): Promise<Conversation | null> => {
    if (!activeWorkspace) return null;
    setError(null);
    try {
      const created = await chatApi.createConversation({
        workspace_id: activeWorkspace.id,
        provider: selectedProvider,
        model: selectedModel,
        system_prompt: systemPrompt,
      });
      setConversations((prev) =>
        prev.some((c) => c.id === created.id) ? prev : [created, ...prev]
      );
      skipNextFetchForConvRef.current = created.id;
      setActiveConvId(created.id);
      setMessages([]);
      return created;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create conversation.");
      return null;
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      await chatApi.deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete conversation.");
    }
  };

  const handleStopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  const handleSend = async (e?: FormEvent) => {
    e?.preventDefault();
    const content = input.trim();
    if (!content || streaming || !activeWorkspace) return;
    setError(null);
    setInput("");

    let targetConvId = activeConvId;
    if (!targetConvId) {
      const created = await handleNewConversation();
      if (!created) return;
      targetConvId = created.id;
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setStreamingBuffer("");

    try {
      await streamChatMessage(
        targetConvId,
        {
          content,
          provider: selectedProvider,
          model: selectedModel,
          use_guardrails: useGuardrails,
          redact_pii: redactPii,
        },
        {
          onMeta: ({ title, user_message, conversation_id }) => {
            setMessages((prev) => upsertById(prev, user_message));
            setConversations((prev) =>
              prev.map((c) =>
                c.id === conversation_id
                  ? { ...c, title, provider: selectedProvider, model: selectedModel }
                  : c
              )
            );
          },
          onDelta: (delta) => {
            setStreamingBuffer((prev) => prev + delta);
          },
          onDone: (assistantMessage) => {
            setMessages((prev) => upsertById(prev, assistantMessage));
            setStreamingBuffer("");
          },
          onError: (detail) => {
            setError(detail);
            setStreamingBuffer("");
          },
        },
        controller.signal
      );

      const updatedUsage = await chatApi.getUsage(activeWorkspace.id);
      setUsage(updatedUsage);
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        setError(err instanceof ApiError ? err.message : "Streaming request failed.");
      }
      setStreamingBuffer("");
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/15 text-accent ring-1 ring-accent/30">
          <Sparkles className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          AI conversations and usage metrics are isolated per workspace. Create an
          organization and workspace in Settings to start chatting.
        </p>
        <Link
          href="/settings"
          className="mt-6 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
        >
          Go to Settings
        </Link>
      </div>
    );
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-canvas">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-borderSubtle bg-surface/80 px-5 py-3 backdrop-blur-md">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-base font-semibold text-slate-100">AI Chat</h1>
          <select
            value={activeWorkspace.id}
            onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200 outline-none focus:border-accent"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name}
              </option>
            ))}
          </select>

          <select
            value={selectedProvider}
            onChange={(e) => handleProviderChange(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200 outline-none focus:border-accent"
          >
            {providers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} {p.available ? "" : "(offline)"}
              </option>
            ))}
          </select>

          <select
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-blue-300 outline-none focus:border-accent"
          >
            {availableModels.length > 0 ? (
              availableModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id}
                </option>
              ))
            ) : (
              <option value={selectedModel}>{selectedModel}</option>
            )}
          </select>

          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ring-1",
              currentProvider?.is_simulator
                ? "bg-amber-500/10 text-amber-300 ring-amber-500/25"
                : currentProvider?.available
                  ? "bg-emerald-500/10 text-emerald-300 ring-emerald-500/25"
                  : "bg-rose-500/10 text-rose-300 ring-rose-500/25"
            )}
            title={currentProvider?.detail}
          >
            <Cpu className="h-3 w-3" />
            {currentProvider?.is_simulator
              ? "Simulator Mode"
              : currentProvider?.available
                ? "Live Provider"
                : "Not Configured"}
          </span>
        </div>

        <div className="flex items-center gap-3">
          {usage ? (
            <div className="hidden xl:flex items-center gap-3 font-mono text-[11px] text-slate-400">
              <span>{usage.total_requests} req</span>
              <span>{usage.total_tokens} tok</span>
              <span>{usage.avg_latency_ms} ms avg</span>
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => setUseGuardrails((prev) => !prev)}
            className={cn(
              "inline-flex items-center gap-1 rounded-lg border px-2 py-1.5 text-[11px] transition-colors",
              useGuardrails
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-borderSubtle bg-canvas text-slate-400 hover:bg-surfaceHover"
            )}
            title="Block prompt injection attempts via AI Harness guardrails"
          >
            Guardrails {useGuardrails ? "ON" : "OFF"}
          </button>
          <button
            type="button"
            onClick={() => setRedactPii((prev) => !prev)}
            className={cn(
              "inline-flex items-center gap-1 rounded-lg border px-2 py-1.5 text-[11px] transition-colors",
              redactPii
                ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                : "border-borderSubtle bg-canvas text-slate-400 hover:bg-surfaceHover"
            )}
            title="Redact emails, phone numbers, SSNs, and API keys before sending to LLM"
          >
            PII {redactPii ? "ON" : "OFF"}
          </button>
          <button
            onClick={() => setShowPromptPanel((prev) => !prev)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs transition-colors",
              showPromptPanel
                ? "border-accent/40 bg-accent/15 text-blue-200"
                : "border-borderSubtle bg-canvas text-slate-300 hover:bg-surfaceHover"
            )}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            System Prompt
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Conversation List */}
        <aside className="hidden md:flex w-64 shrink-0 flex-col border-r border-borderSubtle bg-surface/50">
          <div className="p-3">
            <button
              onClick={() => void handleNewConversation()}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-accent px-3 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-500"
            >
              <MessageSquarePlus className="h-4 w-4" />
              New Chat
            </button>
          </div>
          <div className="flex-1 space-y-1 overflow-y-auto px-2 pb-4">
            {conversations.length === 0 ? (
              <p className="px-3 py-6 text-center text-xs text-slate-500">
                No conversations yet.
              </p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => setActiveConvId(c.id)}
                  className={cn(
                    "group flex cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2 text-xs transition-colors",
                    c.id === activeConvId
                      ? "bg-accent/15 text-blue-200 ring-1 ring-accent/25"
                      : "text-slate-300 hover:bg-surfaceHover/60"
                  )}
                >
                  <span className="truncate">{c.title}</span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDeleteConversation(c.id);
                    }}
                    className="hidden rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300 group-hover:block"
                    title="Delete conversation"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))
            )}
          </div>
        </aside>

        {/* Main Chat Area */}
        <section className="flex flex-1 flex-col overflow-hidden">
          {showPromptPanel ? (
            <div className="border-b border-borderSubtle bg-surface/60 px-6 py-4 space-y-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-slate-300">Templates:</span>
                {STARTER_SYSTEM_PROMPTS.map((tpl) => (
                  <button
                    key={tpl.label}
                    onClick={() => setSystemPrompt(tpl.prompt)}
                    className="rounded-full border border-borderSubtle bg-canvas px-2.5 py-1 text-[11px] text-slate-300 hover:border-accent/40 hover:text-blue-200"
                  >
                    {tpl.label}
                  </button>
                ))}
              </div>
              <textarea
                rows={2}
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                placeholder="System instructions for new conversations..."
              />
            </div>
          ) : null}

          {error ? (
            <div className="mx-6 mt-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : null}

          <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-8">
            <div className="mx-auto max-w-3xl space-y-5">
              {messages.length === 0 && !streamingBuffer ? (
                <div className="rounded-2xl border border-borderSubtle bg-surface/50 p-8 text-center">
                  <Sparkles className="mx-auto h-7 w-7 text-accent" />
                  <h2 className="mt-3 text-lg font-semibold text-white">
                    Start a conversation
                  </h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Switch freely between local Ollama, Hugging Face Inference, custom
                    OpenAI-compatible APIs, or the Local Dev Simulator.
                  </p>
                </div>
              ) : null}

              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={cn(
                    "flex gap-3",
                    msg.role === "user" ? "justify-end" : "justify-start"
                  )}
                >
                  {msg.role !== "user" ? (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-accent ring-1 ring-accent/25">
                      <Bot className="h-4 w-4" />
                    </div>
                  ) : null}

                  <div
                    className={cn(
                      "max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap",
                      msg.role === "user"
                        ? "bg-accent text-white"
                        : msg.error
                          ? "border border-rose-500/30 bg-rose-500/10 text-rose-200"
                          : "border border-borderSubtle bg-surface text-slate-100"
                    )}
                  >
                    {msg.error ? msg.error : msg.content}
                    {msg.role === "assistant" ? (
                      <div className="mt-2 flex flex-wrap items-center gap-3 font-mono text-[10px] text-slate-400">
                        <span>{msg.model || msg.provider}</span>
                        {msg.latency_ms ? <span>{msg.latency_ms} ms</span> : null}
                        {msg.prompt_tokens || msg.completion_tokens ? (
                          <span>
                            {msg.prompt_tokens + msg.completion_tokens} tok
                          </span>
                        ) : null}
                        <span>{formatTime(msg.created_at)}</span>
                      </div>
                    ) : null}
                  </div>

                  {msg.role === "user" ? (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-800 text-slate-300 ring-1 ring-slate-700">
                      <UserIcon className="h-4 w-4" />
                    </div>
                  ) : null}
                </div>
              ))}

              {streamingBuffer ? (
                <div className="flex justify-start gap-3">
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-accent ring-1 ring-accent/25">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div className="max-w-[82%] rounded-2xl border border-accent/30 bg-surface px-4 py-3 text-sm leading-relaxed text-slate-100 whitespace-pre-wrap">
                    {streamingBuffer}
                    <span className="ml-1 inline-block h-3.5 w-1.5 animate-pulse bg-blue-400 align-middle" />
                  </div>
                </div>
              ) : null}

              <div ref={messagesEndRef} />
            </div>
          </div>

          {/* Composer */}
          <form
            onSubmit={handleSend}
            className="border-t border-borderSubtle bg-surface/70 px-4 py-3 lg:px-8"
          >
            <div className="mx-auto flex max-w-3xl items-end gap-2.5">
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void handleSend();
                  }
                }}
                placeholder="Ask OmniMind AI... (Enter to send, Shift+Enter for newline)"
                className="max-h-40 flex-1 resize-none rounded-xl border border-borderSubtle bg-canvas px-4 py-3 text-sm text-slate-100 outline-none transition-colors focus:border-accent"
              />
              {streaming ? (
                <button
                  type="button"
                  onClick={handleStopStreaming}
                  className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 text-xs font-medium text-rose-200 hover:bg-rose-500/25"
                >
                  <Square className="h-3.5 w-3.5" />
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!input.trim()}
                  className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-accent px-4 text-xs font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-50"
                >
                  <SendHorizontal className="h-4 w-4" />
                  Send
                </button>
              )}
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
