import { memo, useState } from 'react';
import {
  BookOpen,
  Check,
  Copy,
  SearchX,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useApp } from '../../hooks/useApp';
import { CITE, citationLinks } from '../../lib/citationLinks';
import { errorText, withoutMarkers } from '../../lib/format';
import { cn } from '../../lib/utils';
import type { Message, Origin, Source } from '../../types/api';
import { Logo } from '../ui/Logo';
import { CitationPreview } from './CitationPreview';
import { SourceCards } from './SourceCards';

const BADGES: Record<Origin, { text: string; style: string; Icon: typeof Check }> = {
  documents: {
    text: 'From documents',
    style: 'bg-docs text-docs-ink',
    Icon: BookOpen,
  },
  general: {
    text: 'General AI',
    style: 'bg-general text-general-ink',
    Icon: Sparkles,
  },
  not_found: {
    text: 'No source found',
    style: 'bg-chip text-muted',
    Icon: SearchX,
  },
};

interface Props {
  threadId: string;
  message: Message;
  /** What the assistant is doing, while this answer is being written. */
  status: string | null;
}

export function AssistantMessage({ threadId, message, status }: Props) {
  const [preview, setPreview] = useState<Source[] | null>(null);
  const { models } = useApp();
  const { origin, content, model } = message;
  const modelName =
    model && (models.find((m) => m.id === model)?.label ?? model.split('/').pop());
  const badge = origin && BADGES[origin];
  // Answers saved before sources were numbered listed every passage found,
  // whether or not it was used.
  const sources = message.sources?.filter((s) => s.number != null) ?? [];

  return (
    <article className="mb-8 animate-rise">
      <div className="mb-2 flex items-center gap-2.5">
        <Logo className="h-[27px] w-[26px] flex-none" />
        <span className="font-semibold">Assistant</span>
        {badge && (
          <span className={cn('tag', badge.style)}>
            <badge.Icon size={14} />
            {badge.text}
          </span>
        )}
        {modelName && (
          <span className="truncate text-[13px] text-faint">{modelName}</span>
        )}
      </div>
      <div className="md:pl-9">
        {origin === 'general' && (
          <p className="mb-2 text-[13px] text-muted">
            Not found in your documents. This answer uses general AI knowledge,
            so check it before relying on it.
          </p>
        )}
        <Answer
          content={content}
          sources={sources}
          streaming={status !== null}
          onCite={setPreview}
        />
        {status && !content && <Thinking text={status} />}
        {!status && (
          <>
            {sources.length > 0 && (
              <SourceCards sources={sources} onOpen={setPreview} />
            )}
            <Actions threadId={threadId} message={message} />
          </>
        )}
      </div>
      {preview && (
        <CitationPreview sources={preview} onClose={() => setPreview(null)} />
      )}
    </article>
  );
}

const PLUGINS = [remarkGfm, citationLinks];

const Answer = memo(function Answer({
  content,
  sources,
  streaming,
  onCite,
}: {
  content: string;
  sources: Source[];
  streaming: boolean;
  onCite: (sources: Source[]) => void;
}) {
  const badge =
    'ml-[3px] rounded-[5px] bg-question px-1.5 py-px align-[2px] text-xs font-medium text-brand';
  return (
    // Images are dropped: text in an uploaded document could make the model
    // emit an image URL that leaks chat content when it loads.
    <div className="answer">
      <Markdown
        remarkPlugins={PLUGINS}
        disallowedElements={['img']}
        components={{
          a: ({ href, children }) => {
            if (!href?.startsWith(CITE))
              return (
                <a href={href} target="_blank" rel="noreferrer">
                  {children}
                </a>
              );
            // Renumbered from 1 in reading order: the model's own numbers
            // count passages it was shown, including ones it did not use.
            const number = Number(href.slice(CITE.length));
            const index = sources.findIndex((s) => s.number === number);
            if (index < 0)
              return streaming ? <span className={badge}>•</span> : null;
            return (
              <button
                type="button"
                className={cn(badge, 'transition hover:brightness-95')}
                aria-label={`Source ${index + 1}: ${sources[index].document_name}`}
                onClick={() => onCite([sources[index]])}
              >
                {index + 1}
              </button>
            );
          },
        }}
      >
        {content}
      </Markdown>
    </div>
  );
});

function Thinking({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2.5 text-muted" role="status">
      <span className="flex gap-1" aria-hidden="true">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      {text}
    </div>
  );
}

function Actions({
  threadId,
  message,
}: {
  threadId: string;
  message: Message;
}) {
  const { chats, toast } = useApp();
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(withoutMarkers(message.content));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      toast('Your browser blocked copying.');
    }
  };

  return (
    <div className="-ml-1.5 mt-2 flex gap-0.5">
      <button
        type="button"
        className="icon-btn p-1.5"
        title="Copy answer"
        aria-label="Copy answer"
        onClick={() => void copy()}
      >
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </button>
      {([1, -1] as const).map((value) => {
        const label = value === 1 ? 'Helpful' : 'Not helpful';
        const active = message.feedback === value;
        const Icon = value === 1 ? ThumbsUp : ThumbsDown;
        return (
          <button
            key={value}
            type="button"
            title={label}
            aria-label={label}
            aria-pressed={active}
            className={cn(
              'icon-btn p-1.5',
              active && 'bg-accent text-accent-ink hover:bg-accent',
            )}
            onClick={() =>
              chats
                .rate(threadId, message, active ? null : value)
                .catch((e: unknown) => toast(errorText(e)))
            }
          >
            <Icon size={16} />
          </button>
        );
      })}
    </div>
  );
}
