import { useEffect } from 'react';
import { MessageSquare, Star } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';
import { ChatComposer } from '../components/chat/ChatComposer';
import { EmptyChat } from '../components/chat/EmptyChat';
import { MessageList } from '../components/chat/MessageList';
import { PageHeader } from '../components/layout/PageHeader';
import { ThreadMenu } from '../components/layout/ThreadMenu';
import { useApp } from '../hooks/useApp';
import { EMPTY_CHAT } from '../hooks/useChats';
import { errorText } from '../lib/format';

export default function ChatPage() {
  const { threadId } = useParams<{ threadId?: string }>();
  const navigate = useNavigate();
  const { threads, chats, mode, model, selected, toast } = useApp();
  const { load } = chats;
  const chat = (threadId && chats.chats[threadId]) || EMPTY_CHAT;
  const thread = threads.threads.find((t) => t.id === threadId);

  useEffect(() => {
    if (threadId) void load(threadId);
  }, [threadId, load]);

  const ask = async (content: string): Promise<boolean> => {
    // The chat is created with its first question, so none are left empty.
    let id = threadId;
    if (!id) {
      try {
        id = (await threads.create()).id;
      } catch (e) {
        toast(errorText(e));
        return false;
      }
    }
    const document_ids = selected.length ? selected.map((d) => d.id) : null;
    void chats.send(id, { content, mode, model: model?.id, document_ids });
    if (!threadId) navigate(`/chat/${id}`);
    return true;
  };

  const star = () => {
    if (!thread) return;
    threads
      .update(thread.id, { starred: !thread.starred })
      .catch((e: unknown) => toast(errorText(e)));
  };

  const empty = !threadId || (chat.loaded && chat.messages.length === 0 && !chat.error);

  return (
    <>
      <PageHeader
        icon={<MessageSquare size={18} />}
        title={thread?.title ?? 'New chat'}
      >
        {thread && (
          <>
            <button
              type="button"
              className="icon-btn"
              title={thread.starred ? 'Remove star' : 'Star conversation'}
              aria-label="Star conversation"
              aria-pressed={thread.starred}
              onClick={star}
            >
              <Star
                size={20}
                className={
                  thread.starred ? 'fill-[#ffcc55] text-[#cf8e19]' : undefined
                }
              />
            </button>
            <ThreadMenu thread={thread} />
          </>
        )}
      </PageHeader>
      {empty ? (
        <EmptyChat onAsk={(question) => void ask(question)} />
      ) : (
        <MessageList key={threadId} threadId={threadId} chat={chat} />
      )}
      <ChatComposer
        key={`composer-${threadId}`}
        streaming={chat.streaming}
        onSend={ask}
        onStop={() => threadId && chats.stop(threadId)}
      />
    </>
  );
}
