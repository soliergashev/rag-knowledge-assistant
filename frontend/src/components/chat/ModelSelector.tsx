import { Check, ChevronDown, Cloud, Server } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import type { ChatModel } from '../../types/api';
import { Popover } from '../ui/Popover';

function describe({ local, available }: ChatModel): string {
  if (!local) return 'Cloud model';
  return available
    ? 'Runs on your own server. Experimental: makes more mistakes.'
    : 'Not installed, or the local model server is not running.';
}

export function ModelSelector() {
  const { models, model, setModel, refreshModels } = useApp();
  if (!model) return null;
  const CurrentIcon = model.local ? Server : Cloud;
  return (
    <Popover
      label={`AI model: ${model.label}`}
      width={320}
      triggerClass="btn min-w-0 gap-[7px] px-2 text-[13px]"
      onOpen={refreshModels}
      trigger={
        <>
          <CurrentIcon size={18} className="flex-none" />
          <span className="hidden truncate md:block">{model.label}</span>
          <ChevronDown size={14} className="flex-none" />
        </>
      }
    >
      {(close) =>
        models.map((option) => {
          const Icon = option.local ? Server : Cloud;
          return (
            <button
              key={option.id}
              type="button"
              aria-pressed={option.id === model.id}
              disabled={!option.available}
              className="btn w-full items-start text-left"
              onClick={() => {
                setModel(option.id);
                close();
              }}
            >
              <Icon size={17} className="mt-0.5 flex-none text-muted" />
              <span className="flex-1">
                {option.label}
                <span className="mt-1 block text-[13px] text-muted">
                  {describe(option)}
                </span>
              </span>
              {option.id === model.id && (
                <Check size={16} className="mt-0.5 text-brand" />
              )}
            </button>
          );
        })
      }
    </Popover>
  );
}
