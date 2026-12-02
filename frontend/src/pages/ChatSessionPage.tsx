import { useParams } from "react-router-dom";
import { ChatView } from "@/features/chat";

export function ChatSessionPage() {
  const { sessionId } = useParams<{ sessionId: string }>();

  return (
    <div className="chat-route">
      <ChatView sessionId={sessionId} />
    </div>
  );
}