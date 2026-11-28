import { ChatView } from "@/features/chat";
import { useI18n } from "@/lib/i18n";

export function ChatPage() {
  const { t } = useI18n();

  return (
    <div className="chat-page">
      <h1 className="sr-only">{t("chat.title")}</h1>
      <ChatView />
    </div>
  );
}