import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { XProvider, Bubble, Sender, Conversations } from "@ant-design/x";
import type { SenderRef } from "@ant-design/x/es/sender/interface";
import { App, Button, Tooltip, Upload as AntdUpload } from "antd";
import { ListChecks, PanelLeft, Plus, Upload as UploadIcon } from "lucide-react";
import { TaskQueuePanel } from "@/features/pipeline";
import { useI18n } from "@/lib/i18n";
import { extractErrorMessage } from "@/lib/api/error";
import type { ChatAction } from "../types/actions";
import { queryGraphRag } from "@/features/graphrag";
import { sendChatMessage } from "../providers/acmgChatProvider";
import {
  type ChatViewProps,
  readInitialQueueOpen,
  roles,
  TASK_QUEUE_STORAGE_KEY,
} from "./chatConfig";
import { SingleSessionChat } from "./SingleSessionChat";
import { useChatProvider } from "./useChatProvider";
import { useSessionConversations } from "./useSessionConversations";
import { useBubbleItems } from "./useBubbleItems";
import { FollowUpSuggestions } from "./FollowUpSuggestions";
import { usePipelineActions } from "./usePipelineActions";
import { useSessionUIState } from "./useSessionUIState";
import type { WelcomeAction } from "./WelcomeBlock";
import type { PipelineSummarySlots } from "./forms";
import { isPdfFile } from "./forms";

// Reserve pinned sidebars for viewports that fit both panels and the composer.
const PINNED_PANELS_QUERY = "(min-width: 1280px)";

function subscribeToPanelViewport(onChange: () => void) {
  const viewport = window.matchMedia(PINNED_PANELS_QUERY);
  viewport.addEventListener("change", onChange);
  return () => viewport.removeEventListener("change", onChange);
}

function getPinnedPanelViewport() {
  return window.matchMedia(PINNED_PANELS_QUERY).matches;
}

function persistQueuePreference(next: boolean) {
  try {
    window.localStorage.setItem(TASK_QUEUE_STORAGE_KEY, next ? "1" : "0");
  } catch {
    // Storage quota or sandboxed env — silently ignore.
  }
}

// ─── Main ChatView ─────────────────────────────────────────────────────

export function ChatView({ processingRunId, sessionId }: ChatViewProps) {
  if (sessionId) {
    return <SingleSessionChat sessionId={sessionId} />;
  }
  return <FullChatView processingRunId={processingRunId} />;
}

// ─── Full Chat View ────────────────────────────────────────────────────

function FullChatView({ processingRunId }: { processingRunId?: string }) {
  const { t } = useI18n();
  const { message } = App.useApp();
  const navigate = useNavigate();

  const panelsPinned = useSyncExternalStore(subscribeToPanelViewport, getPinnedPanelViewport, () => false);
  const [queuePinnedOpen, setQueuePinnedOpen] = useState(readInitialQueueOpen);
  const [conversationsPinnedOpen, setConversationsPinnedOpen] = useState(true);
  const [overlay, setOverlay] = useState<"conversations" | "queue" | null>(null);
  const conversationsOpen = panelsPinned ? conversationsPinnedOpen : overlay === "conversations";
  const taskQueueOpen = panelsPinned ? queuePinnedOpen : overlay === "queue";
  const conversationsId = useId();
  const convToggleRef = useRef<HTMLButtonElement>(null);
  const [isPreparingResponse, setIsPreparingResponse] = useState(false);
  const titleRefreshTimersRef = useRef<number[]>([]);

  useEffect(() => {
    return () => {
      for (const timerId of titleRefreshTimersRef.current) {
        window.clearTimeout(timerId);
      }
      titleRefreshTimersRef.current = [];
    };
  }, []);

  function toggleTaskQueue() {
    if (panelsPinned) {
      const next = !queuePinnedOpen;
      setQueuePinnedOpen(next);
      persistQueuePreference(next);
    } else {
      setOverlay((open) => open === "queue" ? null : "queue");
    }
  }

  function toggleConversations() {
    if (panelsPinned) {
      setConversationsPinnedOpen((open) => !open);
    } else {
      setOverlay((open) => open === "conversations" ? null : "conversations");
    }
  }

  const closeOverlayConversations = useCallback(() => {
    if (!panelsPinned) {
      setOverlay(null);
      convToggleRef.current?.focus();
    }
  }, [panelsPinned]);

  // ── Session & conversation management ──
  // clearSessionUI is called asynchronously inside Modal.confirm's onOk,
  // so a mutable ref breaks the circular dependency with activeConversationKey.
  const clearSessionUIRef = useRef<(id: string) => void>(() => {});

  const {
    isCreating,
    conversations,
    activeConversationKey,
    handleActiveConversationChange,
    createAndActivateSession,
    refreshSessionTitle,
    handleCreateSession,
    conversationsMenu,
  } = useSessionConversations(processingRunId, clearSessionUIRef);

  // ── Provider & message hydration ──
  const { activeProvider, messages, onRequest, isRequesting, abort } =
    useChatProvider(activeConversationKey);
  const onRequestRef = useRef(onRequest);
  onRequestRef.current = onRequest;
  const activeSessionRef = useRef(activeConversationKey);
  activeSessionRef.current = activeConversationKey;
  const lastMessageIdRef = useRef(messages.at(-1)?.id);
  lastMessageIdRef.current = messages.at(-1)?.id;
  const pendingReplyRef = useRef<{ session: string; previousId: string | number | undefined } | null>(null);

  useEffect(() => {
    if (pendingReplyRef.current?.session !== activeConversationKey) pendingReplyRef.current = null;
  }, [activeConversationKey]);

  // ── Per-session ephemeral UI state ──
  const {
    activeForm,
    activeFormSlots,
    activeUploadFile,
    dispatchedActions,
    pipelineStatus,
    setActiveForm,
    setActiveFormSlots,
    setActiveUploadFile,
    openUploadFormForSession,
    setPipelineStatus,
    setDispatchedActions,
    graphResult,
    setGraphResult,
    clearSessionUI,
  } = useSessionUIState(activeConversationKey);

  // Tracks message ids whose graph-qa action has been auto-dispatched, so a
  // read-only knowledge query runs exactly once per assistant message.
  const autoDispatchedGraphRef = useRef<Set<string>>(new Set());

  // Keep the ref in sync so the Modal.confirm onOk always calls the
  // latest clearSessionUI (stable from useState, but good hygiene).
  clearSessionUIRef.current = clearSessionUI;

  const handleDispatchAction = useCallback(
    (action: ChatAction, key?: string) => {
      if (key) {
        setDispatchedActions((prev) => {
          if (prev.has(key)) return prev;
          const next = new Set(prev);
          next.add(key);
          return next;
        });
      }

      if (action.intent === "search-evidence") {
        const params = new URLSearchParams();
        for (const [slot, value] of Object.entries(action.slots ?? {})) {
          if (value) params.set(slot, value);
        }
        const qs = params.toString();
        navigate(qs ? `/evidence?${qs}` : "/evidence");
        return;
      }

      if (action.intent === "review-changes") {
        const filter = action.slots?.filter ?? "all";
        navigate(`/evidence?review_status=${filter ?? "all"}`);
        return;
      }

      if (action.intent === "check-pipeline-status") {
        const runId = action.slots?.run_id;
        navigate(runId ? `/pipeline/${runId}` : "/pipeline");
        return;
      }

      if (action.intent === "confirm-pipeline") {
        if (action.slots?.source_type === "local") {
          setActiveForm("upload-pdf");
          setActiveFormSlots(action.slots ?? { source_type: "local" });
          setActiveUploadFile(null);
          return;
        }
        setActiveForm("confirm-pipeline");
        setActiveFormSlots(action.slots ?? {});
        return;
      }

      if (action.intent === "upload-pdf") {
        setActiveForm("upload-pdf");
        setActiveFormSlots({ source_type: "local", ...(action.slots ?? {}) });
        setActiveUploadFile(null);
        return;
      }

      if (action.intent === "start-pipeline") {
        setActiveForm("confirm-pipeline");
        setActiveFormSlots(action.slots ?? {});
        return;
      }

      message.info(
        `${action.intent} is recognised but its dedicated form is not implemented yet.`,
      );
    },
    [
      message,
      navigate,
      setActiveForm,
      setActiveFormSlots,
      setActiveUploadFile,
      setDispatchedActions,
    ],
  );

  const scheduleTitleRefresh = useCallback(
    (sessionKey: string) => {
      void refreshSessionTitle(sessionKey);
      const retryDelays = [3000, 10000, 25000];
      const timerIds = retryDelays.map((delay) =>
        window.setTimeout(() => {
          void refreshSessionTitle(sessionKey);
        }, delay),
      );
      titleRefreshTimersRef.current.push(...timerIds);
    },
    [refreshSessionTitle],
  );

  // ── Send message: create session if needed, POST to persist, then stream AI reply ──
  //
  // NOTE: We use onRequest from useXChat (not provider.request directly)
  // because onRequest also manages local message state (user bubble,
  // loading indicator, streaming updates). The double-rAF ensures the
  // React state update from createAndActivateSession has committed and
  // the derived `activeProvider` points at the new session's provider
  // before onRequest dispatches the SSE stream.
  const handleSendMessage = useCallback(
    async (content: string) => {
      const trimmed = content.trim();
      if (!trimmed) return;

      setActiveForm(null);
      setActiveFormSlots(null);
      setIsPreparingResponse(true);

      try {
        let sessionKey = activeConversationKey;
        if (!sessionKey) {
          sessionKey = await createAndActivateSession();
          // Wait for the provider re-render to commit.
          await new Promise<void>((resolve) => {
            requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
          });
        }

        await sendChatMessage(sessionKey, trimmed);
        if (activeSessionRef.current !== sessionKey) return;
        scheduleTitleRefresh(sessionKey);
        pendingReplyRef.current = { session: sessionKey, previousId: lastMessageIdRef.current };
        onRequestRef.current({
          messages: [{ role: "user" as const, content: trimmed }],
        });
      } catch (err) {
        message.error(extractErrorMessage(err, "Failed to send message"));
      } finally {
        setIsPreparingResponse(false);
      }
    },
    [
      activeConversationKey,
      createAndActivateSession,
      message,
      scheduleTitleRefresh,
      setActiveForm,
      setActiveFormSlots,
    ],
  );

  const handleOpenUploadTask = useCallback(
    async (
      file: File | null = null,
      slots: PipelineSummarySlots = { source_type: "local" },
    ) => {
      try {
        let sessionKey = activeConversationKey;
        if (!sessionKey) {
          sessionKey = await createAndActivateSession();
        }
        const nextSlots: PipelineSummarySlots = {
          source_type: "local",
          ...slots,
          ...(file ? { filename: file.name } : {}),
        };
        openUploadFormForSession(sessionKey, nextSlots, file);
      } catch (err) {
        message.error(extractErrorMessage(err, "Failed to open upload task"));
      }
    },
    [
      activeConversationKey,
      createAndActivateSession,
      message,
      openUploadFormForSession,
    ],
  );

  const handleSenderPdfUpload = useCallback(
    (file: File) => {
      if (!isPdfFile(file)) {
        void message.error(t("pipeline.error.pdfOnly"));
        return AntdUpload.LIST_IGNORE;
      }
      void handleOpenUploadTask(file);
      return false;
    },
    [handleOpenUploadTask, message, t],
  );

  const handlePasteFile = useCallback(
    (files: FileList) => {
      const file = Array.from(files).find(isPdfFile);
      if (!file) {
        void message.error(t("pipeline.error.pdfOnly"));
        return;
      }
      void handleOpenUploadTask(file);
    },
    [handleOpenUploadTask, message, t],
  );

  const handleWelcomeAction = useCallback(
    (action: WelcomeAction) => {
      void handleSendMessage(action.message);
    },
    [handleSendMessage],
  );

  const handleSelectConversation = useCallback((key: string) => {
    if (key !== activeConversationKey) {
      pendingReplyRef.current = null;
      if (activeForm === "confirm-pipeline") {
        setActiveForm(null);
        setActiveFormSlots(null);
      }
    }
    handleActiveConversationChange(key);
    closeOverlayConversations();
  }, [activeConversationKey, activeForm, handleActiveConversationChange, closeOverlayConversations, setActiveForm, setActiveFormSlots]);

  const handleNewChat = useCallback(() => {
    pendingReplyRef.current = null;
    if (activeForm === "confirm-pipeline") {
      setActiveForm(null);
      setActiveFormSlots(null);
    }
    closeOverlayConversations();
    void (async () => {
      const sessionKey = await handleCreateSession();
      if (sessionKey) {
        clearSessionUI(sessionKey);
      }
    })();
  }, [activeForm, clearSessionUI, closeOverlayConversations, handleCreateSession, setActiveForm, setActiveFormSlots]);

  // ── Auto-dispatch read-only knowledge-graph questions ──
  //
  // Unlike the click-to-run action bubbles, a graph-qa action is answered
  // automatically: once the assistant message finishes streaming, we call the
  // GraphRAG engine and render the grounded answer + subgraph inline. The
  // chat router only signals intent; it never fabricates the answer.
  const runGraphQuery = useCallback(
    async (dispatchKey: string, question: string) => {
      setGraphResult({ dispatchKey, question, status: "loading" });
      try {
        const res = await queryGraphRag({ question });
        setGraphResult({
          dispatchKey,
          question,
          status: "done",
          answer: res.answer,
          subgraph: res.subgraph,
        });
      } catch (err) {
        setGraphResult({
          dispatchKey,
          question,
          status: "error",
          error: extractErrorMessage(err, "Knowledge graph query failed"),
        });
      }
    },
    [setGraphResult],
  );

  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last) return;
    if (last.status === "loading" || last.status === "updating") return;

    const msg = last.message as { role: string; action?: ChatAction };
    if (msg.role !== "assistant" || msg.action?.intent !== "graph-qa") return;

    const key = String(last.id ?? messages.length - 1);
    if (autoDispatchedGraphRef.current.has(key)) return;
    autoDispatchedGraphRef.current.add(key);

    const previousUser = [...messages]
      .reverse()
      .find((m) => (m.message as { role: string }).role === "user");
    const question =
      msg.action?.slots?.question ||
      (previousUser?.message as { content?: string })?.content ||
      "";
    if (!question) return;

    void runGraphQuery(key, question);
  }, [messages, runGraphQuery]);

  useEffect(() => {
    const pending = pendingReplyRef.current;
    if (!pending || pending.session !== activeConversationKey) return;
    const last = messages.at(-1);
    if (!last || last.id === pending.previousId || last.message.role !== "assistant") return;
    if (last.status === "loading" || last.status === "updating") return;
    pendingReplyRef.current = null;
    const action = last.message.action;
    if (last.status === "success" && action?.intent === "confirm-pipeline" && action.slots?.source_type !== "local") {
      handleDispatchAction(action, String(last.id));
    }
  }, [activeConversationKey, messages, handleDispatchAction]);

  // ── Pipeline actions ──
  const {
    handlePipelineConfirm,
    handleLocalUploadSubmit,
    isPipelineSubmitting,
  } = usePipelineActions({
    pipelineStatus,
    setActiveForm,
    setActiveFormSlots,
    setPipelineStatus,
  });

  // ── Build bubble items ──
  const { items: bubbleItems, followUp } = useBubbleItems({
    conversationKey: activeConversationKey,
    messages,
    activeForm,
    activeFormSlots,
    activeUploadFile,
    pipelineStatus,
    graphResult,
    isRequesting,
    isPreparingResponse,
    isPipelineSubmitting,
    dispatchedActions,
    handleDispatchAction,
    handlePipelineConfirm,
    handleLocalUploadSubmit,
    handleWelcomeAction,
    setActiveForm,
    setActiveFormSlots,
  });

  // Sender ref: lets us clear the input after a successful send.
  const senderRef = useRef<SenderRef>(null);
  const handleSubmitAndClear = useCallback(
    (content: string) => {
      void handleSendMessage(content).finally(() => {
        // Clear unconditionally so a failed send still resets the UI
        // (the error is surfaced via message in the catch branch).
        senderRef.current?.clear();
      });
    },
    [handleSendMessage],
  );


  const conversationToggleLabel = t(conversationsOpen ? "chat.collapseConversations" : "chat.expandConversations");

  return (
    <XProvider>
      <div className="chat-workspace ls-panel ls-panel--flush">
        <header className="cv-toolbar ls-toolbar ls-toolbar--ruled">
          <h1 className="cv-route-title ls-section-title">{t("chat.title")}</h1>
          <div className="cv-toolbar-actions">
            <Tooltip title={conversationToggleLabel}>
              <button
                ref={convToggleRef}
                type="button"
                onClick={toggleConversations}
                aria-label={conversationToggleLabel}
                aria-expanded={conversationsOpen}
                aria-controls={conversationsId}
                className="cv-conv-toggle cv-panel-toggle ls-pill ls-pill-outline"
              >
                <PanelLeft size={16} aria-hidden />
              </button>
            </Tooltip>
            <button
              type="button"
              onClick={toggleTaskQueue}
              aria-pressed={taskQueueOpen}
              aria-label={taskQueueOpen ? t("chat.hideTaskQueue") : t("chat.showTaskQueue")}
              className="cv-tq-btn cv-panel-toggle ls-pill ls-pill-outline"
            >
              <ListChecks size={14} aria-hidden />
              <span>{t("chat.taskQueue")}</span>
            </button>
          </div>
        </header>

        <div className="cv-body" data-pinned-panels={panelsPinned}>
          <div
            id={conversationsId}
            className="chat-conv-list"
            data-collapsed={!conversationsOpen}
            hidden={!conversationsOpen}
          >
            <div className="cv-conv-actions">
              <button
                type="button"
                className="ls-pill ls-pill-solid"
                disabled={isCreating}
                onClick={handleNewChat}
              >
                <Plus size={14} aria-hidden />
                {t("chat.newSession")}
              </button>
            </div>
            <Conversations
              className="cv-conversations"
              items={conversations}
              activeKey={activeConversationKey}
              onActiveChange={handleSelectConversation}
              menu={conversationsMenu}
            />
          </div>

          <Bubble.List className="cv-stream" items={bubbleItems} role={roles} autoScroll />
          {taskQueueOpen && <TaskQueuePanel onClose={toggleTaskQueue} />}

          <div className="cv-composer">
            {followUp.show && (
              <FollowUpSuggestions
                content={followUp.lastAssistantContent}
                disabled={isRequesting || isPreparingResponse || isPipelineSubmitting}
                onPick={handleWelcomeAction}
              />
            )}
            <Sender
              ref={senderRef}
              loading={isRequesting || isPreparingResponse}
              onCancel={() => {
                // Cancel via the provider first, then clean up SDK state.
                try {
                  activeProvider?.abort();
                } catch {
                  // noop
                }
                try {
                  abort?.();
                } catch {
                  // noop
                }
              }}
              onSubmit={handleSubmitAndClear}
              onPasteFile={handlePasteFile}
              placeholder={t("chat.agentPlaceholder")}
              prefix={
                <Tooltip title={t("chat.upload.open")}>
                  <AntdUpload
                    accept="application/pdf,.pdf"
                    maxCount={1}
                    showUploadList={false}
                    beforeUpload={handleSenderPdfUpload}
                    disabled={isRequesting || isPreparingResponse || isPipelineSubmitting}
                  >
                    <Button
                      type="text"
                      size="small"
                      icon={<UploadIcon size={16} />}
                      aria-label={t("chat.upload.open")}
                      disabled={isRequesting || isPreparingResponse || isPipelineSubmitting}
                    />
                  </AntdUpload>
                </Tooltip>
              }
            />
          </div>
        </div>
      </div>
    </XProvider>
  );
}
