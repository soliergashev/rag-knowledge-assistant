import { useLayoutEffect, useRef, useState } from 'react';
import { Paperclip, Send, Square } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { useWorkspace } from '../../hooks/useWorkspace';
import { isProcessing } from '../../lib/api';
import { ACCEPTED } from '../../lib/files';
import { SearchNotice } from '../documents/SearchNotice';
import { AnswerModeSelector } from './AnswerModeSelector';
import { DocumentSelector } from './DocumentSelector';
import { ModelSelector } from './ModelSelector';

const MAX_HEIGHT = 200;

interface Props {
  streaming: boolean;
  /** Resolves to false if the question could not be sent. */
  onSend: (question: string) => Promise<boolean>;
  onStop: () => void;
}

export function ChatComposer({ streaming, onSend, onStop }: Props) {
  const { selected, select, library, uploadFiles } = useApp();
  const { canUpload } = useWorkspace();
  const [text, setText] = useState('');
  const area = useRef<HTMLTextAreaElement>(null);
  const files = useRef<HTMLInputElement>(null);

  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }, [text]);

  const waiting = selected.some(isProcessing);
  const uploading = library.uploads.filter((u) => !u.error);
  const failed = library.uploads.filter((u) => u.error);
  const canSend = text.trim() !== '' && !streaming && !waiting;

  const submit = async () => {
    if (!canSend) return;
    setText('');
    if (!(await onSend(text.trim()))) setText(text);
  };

  const attach = async (list: FileList | null) => {
    const picked = [...(list ?? [])];
    if (files.current) files.current.value = '';
    if (picked.length === 0) return;
    const added = await uploadFiles(picked);
    if (added.length > 0) select(added.map((d) => d.id));
  };

  return (
    <footer className="mx-auto w-[91%] max-w-[800px] flex-none">
      {/* Documents picked by hand are always searched. */}
      {selected.length === 0 && <SearchNotice className="mt-3" />}
      <div className="mt-3 rounded-[19px] border border-edge bg-card p-2.5 shadow-[0_4px_18px_#1c366510,0_1px_3px_#15255007] transition duration-150 focus-within:border-[--focus] md:p-[15px]">
        <textarea
          ref={area}
          autoFocus={window.matchMedia('(min-width: 801px)').matches}
          rows={1}
          maxLength={8000}
          value={text}
          placeholder="Ask about your documents…"
          aria-label="Ask a question"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void submit();
            }
          }}
          className="mb-2 block min-h-[38px] w-full resize-none bg-transparent p-1 text-base leading-[1.45] outline-none"
        />
        <div className="flex items-center gap-px md:gap-1.5">
          {canUpload && (
            <button
              type="button"
              className="icon-btn"
              title="Upload documents"
              aria-label="Upload documents"
              onClick={() => files.current?.click()}
            >
              <Paperclip size={18} />
            </button>
          )}
          <input
            ref={files}
            type="file"
            hidden
            multiple
            accept={ACCEPTED.join(',')}
            onChange={(e) => void attach(e.target.files)}
          />
          <DocumentSelector />
          <AnswerModeSelector />
          <ModelSelector />
          {streaming ? (
            <button
              type="button"
              className="btn-primary ml-auto rounded-xl p-2.5"
              title="Stop"
              aria-label="Stop generating"
              onClick={onStop}
            >
              <Square size={18} fill="currentColor" />
            </button>
          ) : (
            <button
              type="button"
              className="btn-primary ml-auto rounded-xl p-2.5"
              title="Send"
              aria-label="Send"
              disabled={!canSend}
              onClick={() => void submit()}
            >
              <Send size={18} />
            </button>
          )}
        </div>
      </div>
      <p className="mx-0 my-3 text-center text-xs text-faint" aria-live="polite">
        {uploading.length > 0
          ? `Uploading ${uploading[0].name}…`
          : failed.length > 0
            ? `${failed[0].name}: ${failed[0].error}`
            : waiting
              ? 'Your document is being processed. You can ask about it in a moment.'
              : 'Answers can contain mistakes. Check important information against your sources.'}
      </p>
    </footer>
  );
}
