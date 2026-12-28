import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { cn } from '../../lib/utils';

interface Props {
  label: string;
  trigger: ReactNode;
  triggerClass?: string;
  width?: number;
  onOpen?: () => void;
  /** Receives a function that closes the popover. */
  children: (close: () => void) => ReactNode;
}

interface Anchor {
  button: HTMLElement;
  rect: DOMRect;
}

const GAP = 6;
const MARGIN = 8;

/**
 * A button that opens a floating panel. The panel is attached to the page body,
 * so scrolling lists and tables cannot clip it, and it opens toward whichever
 * side of the button has more room.
 */
export function Popover({
  label,
  trigger,
  triggerClass = 'icon-btn',
  width = 200,
  onOpen,
  children,
}: Props) {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const panel = useRef<HTMLDivElement>(null);

  const close = () => {
    setAnchor(null);
    anchor?.button.focus({ preventScroll: true });
  };

  useEffect(() => {
    if (!anchor) return;
    const { button } = anchor;
    panel.current?.querySelector<HTMLElement>('button, input')?.focus();

    const dismiss = () => setAnchor(null);
    const onPointer = (e: PointerEvent) => {
      const target = e.target as Node;
      if (!panel.current?.contains(target) && !button.contains(target))
        dismiss();
    };
    // Only when the button moved: a scroll event can arrive after the click.
    const onScroll = () => {
      if (Math.abs(button.getBoundingClientRect().top - anchor.rect.top) > 2)
        dismiss();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        dismiss();
        button.focus();
      }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      const items = [
        ...(panel.current?.querySelectorAll<HTMLElement>('button, input') ?? []),
      ];
      const at = items.indexOf(document.activeElement as HTMLElement);
      const step = e.key === 'ArrowDown' ? 1 : -1;
      items[(at + step + items.length) % items.length]?.focus();
      e.preventDefault();
    };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('scroll', onScroll, true);
    document.addEventListener('keydown', onKey);
    window.addEventListener('resize', dismiss);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('scroll', onScroll, true);
      document.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', dismiss);
    };
  }, [anchor]);

  return (
    <>
      <button
        type="button"
        className={triggerClass}
        title={label}
        aria-label={label}
        aria-haspopup="dialog"
        aria-expanded={anchor !== null}
        onClick={(e) => {
          e.stopPropagation();
          const button = e.currentTarget;
          if (!anchor) onOpen?.();
          setAnchor(
            anchor ? null : { button, rect: button.getBoundingClientRect() },
          );
        }}
      >
        {trigger}
      </button>
      {anchor &&
        createPortal(
          <div
            ref={panel}
            role="dialog"
            aria-label={label}
            style={position(anchor.rect, width)}
            className="fixed z-50 animate-pop overflow-y-auto rounded-xl border border-edge bg-card p-1.5 text-ink shadow-xl"
          >
            {children(close)}
          </div>,
          document.body,
        )}
    </>
  );
}

function position(anchor: DOMRect, wanted: number) {
  const width = Math.min(wanted, window.innerWidth - 2 * MARGIN);
  const alignRight = anchor.left + width > window.innerWidth - MARGIN;
  const left = alignRight ? anchor.right - width : anchor.left;
  const above = anchor.top;
  const below = window.innerHeight - anchor.bottom;
  const room = Math.max(above, below) - GAP - MARGIN;
  return {
    width,
    left: Math.max(MARGIN, left),
    maxHeight: Math.min(room, 380),
    ...(below >= above
      ? { top: anchor.bottom + GAP }
      : { bottom: window.innerHeight - anchor.top + GAP }),
  };
}

export function MenuItem({
  icon,
  danger,
  onClick,
  children,
}: {
  icon?: ReactNode;
  danger?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn('btn w-full text-left', danger && 'text-danger-ink')}
    >
      {icon}
      {children}
    </button>
  );
}
