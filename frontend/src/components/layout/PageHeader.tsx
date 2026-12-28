import type { ReactNode } from 'react';
import { PanelLeft } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { ThemeToggle } from './ThemeToggle';

interface Props {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
}

export function PageHeader({ icon, title, children }: Props) {
  const { sidebar } = useApp();
  return (
    <header className="flex h-[57px] flex-none items-center gap-1 border-b border-line px-3 md:h-[69px] md:gap-2.5 md:px-7">
      {!sidebar.visible && (
        <button
          type="button"
          className="icon-btn"
          title="Open sidebar"
          aria-label="Open sidebar"
          onClick={sidebar.show}
        >
          <PanelLeft size={18} />
        </button>
      )}
      <span className="hidden text-faint md:block">{icon}</span>
      <h1 className="min-w-0 truncate text-[15px] font-semibold tracking-tight md:text-base">
        {title}
      </h1>
      <div className="ml-auto flex items-center gap-1">
        <ThemeToggle />
        {children}
      </div>
    </header>
  );
}
