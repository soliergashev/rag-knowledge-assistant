import { NavLink } from 'react-router-dom';
import { cn } from '../lib/utils';

export function TopNav() {
  const linkCls = ({ isActive }: { isActive: boolean }) =>
    cn(
      'rounded px-2 py-1 text-sm transition',
      isActive
        ? 'bg-slate-900 text-white'
        : 'text-slate-700 hover:bg-slate-100',
    );
  return (
    <nav className="flex items-center gap-2 border-b border-slate-200 bg-white px-4 py-2">
      <NavLink to="/chat" className={linkCls}>
        Chat
      </NavLink>
      <NavLink to="/documents" className={linkCls}>
        Documents
      </NavLink>
    </nav>
  );
}
