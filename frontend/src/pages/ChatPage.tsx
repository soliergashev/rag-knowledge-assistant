import { useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { ChatInput } from '../components/ChatInput';
import { MessageList } from '../components/MessageList';
import { ThreadSidebar } from '../components/ThreadSidebar';
import { useChat } from '../hooks/useChat';
import { useThreads } from '../hooks/useThreads';

export default function ChatPage() {
  const { threadId } = useParams<{ threadId?: string }>();
  const navigate = useNavigate();
  const { user, signOut } = useAuth();
  const {
    threads,
    loading: threadsLoading,
    create,
    remove,
    updateTitle,
  } = useThreads();

  const activeId = threadId ?? null;

  const { messages, send, isStreaming, activeTool, error } = useChat({
    threadId: activeId,
    onTitle: updateTitle,
  });

  const handleNew = async () => {
    const t = await create();
    navigate(`/chat/${t.id}`);
  };

  const handleDelete = async (id: string) => {
    await remove(id);
    if (id === activeId) navigate('/chat');
  };

  return (
    <div className="flex h-full">
      <ThreadSidebar
        threads={threads}
        activeId={activeId}
        loading={threadsLoading}
        onSelect={(id) => navigate(`/chat/${id}`)}
        onNew={handleNew}
        onDelete={handleDelete}
        onSignOut={signOut}
        userEmail={user?.email}
      />
      <main className="flex flex-1 flex-col bg-slate-50">
        {!activeId ? (
          <div className="flex flex-1 items-center justify-center text-slate-500">
            Select a chat or start a new one.
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-hidden">
              <MessageList messages={messages} activeTool={activeTool} />
            </div>
            {error && (
              <div className="border-t border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
                {error}
              </div>
            )}
            <ChatInput onSend={send} disabled={isStreaming} />
          </>
        )}
      </main>
    </div>
  );
}
