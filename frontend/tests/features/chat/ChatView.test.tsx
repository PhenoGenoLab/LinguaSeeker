import "@testing-library/jest-dom/vitest";

import type React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ChatView } from "../../../src/features/chat/components/ChatView";
import type { MessageInfo } from "@ant-design/x-sdk/es/x-chat";
import type { ChatBubbleMessage } from "../../../src/features/chat/utils/messageHistory";

const liveConfirmation: MessageInfo<ChatBubbleMessage> = {
  id: "confirmation",
  status: "success",
  message: {
    role: "assistant",
    content: "Review the task before starting.",
    action: {
      intent: "confirm-pipeline",
      slots: { source_type: "online", identifiers: "12345", workflow: "bilingual-source-review" },
    },
  },
};
let messages: MessageInfo<ChatBubbleMessage>[];
let initialSession: string;

const mocks = vi.hoisted(() => ({
  createAndActivateSession: vi.fn(),
  refreshSessionTitle: vi.fn(),
  onRequest: vi.fn(),
  sendChatMessage: vi.fn(),
  handlePipelineConfirm: vi.fn(),
}));

vi.mock("react-router-dom", async (importOriginal) => ({
  ...await importOriginal<typeof import("react-router-dom")>(),
  useNavigate: () => vi.fn(),
}));

vi.mock("@/lib/i18n", () => ({
  useI18n: () => ({ t: (key: string) => key }),
}));

vi.mock("@/features/pipeline", () => ({
  TaskQueuePanel: () => <aside data-testid="task-queue" />,
}));

vi.mock("../../../src/features/chat/providers/acmgChatProvider", () => ({
  sendChatMessage: mocks.sendChatMessage,
}));

vi.mock("../../../src/features/chat/components/useChatProvider", () => ({
  useChatProvider: (activeConversationKey?: string) => ({
    activeProvider: activeConversationKey ? { abort: vi.fn() } : undefined,
    messages,
    onRequest: activeConversationKey ? mocks.onRequest : undefined,
    isRequesting: false,
    abort: vi.fn(),
  }),
}));

vi.mock("../../../src/features/chat/components/usePipelineActions", () => ({
  usePipelineActions: () => ({
    handlePipelineConfirm: mocks.handlePipelineConfirm,
    handleLocalUploadSubmit: vi.fn(),
    isPipelineSubmitting: false,
  }),
}));

vi.mock("../../../src/features/chat/components/useSessionConversations", async () => {
  const React = await import("react");
  return {
    useSessionConversations: () => {
      const [activeConversationKey, setActiveConversationKey] =
        React.useState(initialSession);
      return {
        isCreating: false,
        conversations: [],
        activeConversationKey,
        handleActiveConversationChange: setActiveConversationKey,
        createAndActivateSession: async () => {
          const sessionId = await mocks.createAndActivateSession();
          setActiveConversationKey(sessionId);
          return sessionId;
        },
        refreshSessionTitle: mocks.refreshSessionTitle,
        handleCreateSession: vi.fn(),
        conversationsMenu: vi.fn(),
      };
    },
  };
});

vi.mock("@ant-design/x", async () => {
  const React = await import("react");
  const Sender = React.forwardRef(
    (
      props: {
        onSubmit?: (value: string) => void;
      },
      ref: React.Ref<{ clear: () => void }>,
    ) => {
      React.useImperativeHandle(ref, () => ({ clear: vi.fn() }));
      return (
        <button
          aria-label="send test message"
          type="button"
          onClick={() => props.onSubmit?.("Hello from test")}
        >
          Send
        </button>
      );
    },
  );
  Sender.displayName = "MockSender";

  return {
    XProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    Bubble: { List: ({ items }: { items: { key: string; content: string; contentRender?: (content: string) => React.ReactNode }[] }) => (
      <div data-testid="bubble-list">{items.map(({ key, content, contentRender }) => (
        <div key={key}>{contentRender ? contentRender(content) : content}</div>
      ))}</div>
    ) },
    Sender,
    Conversations: ({ onActiveChange }: { onActiveChange: (key: string) => void }) => (
      <nav data-testid="conversations"><button onClick={() => onActiveChange("another-session")}>Switch session</button></nav>
    ),
  };
});

vi.mock("antd", async (importOriginal) => {
  const actual = await importOriginal<typeof import("antd")>();
  return {
    ...actual,
    App: {
      ...actual.App,
      useApp: () => ({
        message: { error: vi.fn(), info: vi.fn(), success: vi.fn() },
      }),
    },
  };
});

beforeEach(() => {
  messages = [];
  initialSession = "";
  mocks.createAndActivateSession.mockResolvedValue("new-session");
  mocks.sendChatMessage.mockResolvedValue(undefined);
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    window.setTimeout(() => callback(performance.now()), 0);
    return 1;
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("ChatView", () => {
  it("keeps conversations available on wide screens despite a stale collapse preference", () => {
    window.localStorage.setItem("chat.convCollapsed", "1");
    const matchMedia = window.matchMedia;
    vi.stubGlobal("matchMedia", (query: string) => ({
      ...matchMedia(query),
      matches: query === "(min-width: 1280px)",
    }));

    render(<ChatView />);

    expect(screen.getByRole("button", { name: "chat.collapseConversations" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("conversations")).toBeVisible();
  });

  it("starts SSE with the latest onRequest after creating the first session", async () => {
    render(<ChatView />);

    fireEvent.click(screen.getByRole("button", { name: /send test message/i }));

    await waitFor(() => {
      expect(mocks.sendChatMessage).toHaveBeenCalledWith(
        "new-session",
        "Hello from test",
      );
    });
    await waitFor(() => {
      expect(mocks.onRequest).toHaveBeenCalledWith({
        messages: [{ role: "user", content: "Hello from test" }],
      });
    });
    expect(mocks.refreshSessionTitle).toHaveBeenCalledWith("new-session");
  });

  it("reveals only the confirmation for the completed live reply, without starting a run", async () => {
    initialSession = "existing-session";
    messages = [{ ...liveConfirmation, id: "historical" }];
    const { rerender } = render(<ChatView />);
    expect(screen.queryByText("chat.summary.heading")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "send test message" }));
    await waitFor(() => expect(mocks.onRequest).toHaveBeenCalledTimes(1));

    messages = [...messages, { ...liveConfirmation, status: "updating" }];
    rerender(<ChatView />);
    expect(screen.queryByText("chat.summary.heading")).not.toBeInTheDocument();

    messages = [liveConfirmation];
    rerender(<ChatView />);
    expect(screen.getByText("chat.summary.heading")).toBeVisible();
    expect(screen.getByText("chat.summary.bilingualReview")).toBeVisible();
    expect(screen.queryByTestId("chat-action-bubble")).not.toBeInTheDocument();
    expect(mocks.handlePipelineConfirm).not.toHaveBeenCalled();
  });

  it("does not auto-open an action delivered by a switched session's history", async () => {
    initialSession = "existing-session";
    const { rerender } = render(<ChatView />);
    fireEvent.click(screen.getByRole("button", { name: "send test message" }));
    await waitFor(() => expect(mocks.onRequest).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "chat.expandConversations" }));
    fireEvent.click(screen.getByRole("button", { name: "Switch session" }));
    messages = [liveConfirmation];
    rerender(<ChatView />);
    expect(screen.queryByText("chat.summary.heading")).not.toBeInTheDocument();
    expect(screen.getByTestId("chat-action-bubble")).toBeVisible();
  });

  it("leaves local confirmation as a manually opened PDF upload", async () => {
    initialSession = "existing-session";
    const { rerender } = render(<ChatView />);
    fireEvent.click(screen.getByRole("button", { name: "send test message" }));
    await waitFor(() => expect(mocks.onRequest).toHaveBeenCalledTimes(1));
    messages = [{ ...liveConfirmation, message: { ...liveConfirmation.message, action: { intent: "confirm-pipeline", slots: { source_type: "local" } } } }];
    rerender(<ChatView />);
    expect(screen.queryByText("chat.upload.heading")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("chat-action-bubble"));
    expect(screen.getByText("chat.upload.heading")).toBeVisible();
  });
});
