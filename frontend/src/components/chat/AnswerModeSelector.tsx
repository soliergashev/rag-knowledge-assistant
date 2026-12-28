import { BookOpen, Check, ChevronDown, Sparkles } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import type { AnswerMode } from '../../types/api';
import { Popover } from '../ui/Popover';

const MODES: Record<
  AnswerMode,
  { short: string; name: string; text: string; Icon: typeof Check }
> = {
  documents: {
    short: 'Docs only',
    name: 'Documents only',
    text: 'Answers only from your documents, and says so when they have no answer.',
    Icon: BookOpen,
  },
  auto: {
    short: 'Auto',
    name: 'Auto',
    text: 'Searches your documents first, then uses general AI knowledge if they have no answer.',
    Icon: Sparkles,
  },
};

export function AnswerModeSelector() {
  const { mode, setMode } = useApp();
  const current = MODES[mode];
  return (
    <Popover
      label={`Answer mode: ${current.name}`}
      width={320}
      triggerClass="btn flex-none gap-[7px] bg-question px-2 text-[13px] text-accent-ink"
      trigger={
        <>
          <current.Icon size={18} className="hidden md:block" />
          {current.short}
          <ChevronDown size={14} />
        </>
      }
    >
      {(close) =>
        (Object.keys(MODES) as AnswerMode[]).map((key) => {
          const { name, text, Icon } = MODES[key];
          return (
            <button
              key={key}
              type="button"
              aria-pressed={key === mode}
              className="btn w-full items-start text-left"
              onClick={() => {
                setMode(key);
                close();
              }}
            >
              <Icon size={17} className="mt-0.5 flex-none text-muted" />
              <span className="flex-1">
                {name}
                <span className="mt-1 block text-[13px] text-muted">{text}</span>
              </span>
              {key === mode && <Check size={16} className="mt-0.5 text-brand" />}
            </button>
          );
        })
      }
    </Popover>
  );
}
