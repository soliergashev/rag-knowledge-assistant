import { Folder, LogOut, Moon, PanelLeft, Plus, Search, Settings, Sun, Users } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useApp } from '../../hooks/useApp';
import { useAuth } from '../../hooks/useAuth';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useTheme } from '../../hooks/useTheme';
import { useWorkspace } from '../../hooks/useWorkspace';
import { cn } from '../../lib/utils';
import { Logo } from '../ui/Logo';
import { MenuItem, Popover } from '../ui/Popover';
import { ConversationList } from './ConversationList';

const ITEM =
  'btn w-full gap-3 px-[13px] py-[11px] font-medium text-nav';
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent);

export function Sidebar({ onSearch }: { onSearch: () => void }) {
  const { sidebar, startChat, library } = useApp();
  const { isAdmin, members } = useWorkspace();
  const mobile = useMediaQuery('(max-width: 800px)');
  const { visible, hide } = sidebar;
  const afterNavigate = () => {
    if (mobile) hide();
  };

  return (
    <>
      {mobile && visible && (
        <div
          className="fixed inset-0 z-20 bg-[--backdrop]"
          onClick={hide}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Sidebar"
        inert={!visible}
        className={cn(
          'flex-none overflow-hidden bg-side transition-all duration-200',
          mobile
            ? 'fixed inset-y-0 left-0 z-30 w-[268px] shadow-2xl'
            : visible
              ? 'w-[268px] border-r border-line'
              : 'w-0',
          mobile && !visible && '-translate-x-full shadow-none',
        )}
      >
        <div className="flex h-full w-[267px] flex-col px-4">
          <div className="flex h-[69px] flex-none items-center gap-2.5 px-1">
            <Logo className="h-8 w-[31px] flex-none" />
            <span className="text-[15px] font-semibold leading-tight tracking-tight">
              RAG Knowledge Assistant
            </span>
            <button
              type="button"
              className="icon-btn ml-auto"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              onClick={hide}
            >
              <PanelLeft size={18} />
            </button>
          </div>
          <button
            type="button"
            className="btn-primary mb-[15px] mt-[13px] justify-start"
            onClick={() => {
              startChat();
              afterNavigate();
            }}
          >
            <Plus size={18} />
            New chat
          </button>
          <button type="button" className={ITEM} onClick={onSearch}>
            <Search size={18} />
            Search chats
            <kbd className="ml-auto rounded-[5px] border border-line bg-field px-1.5 py-0.5 font-sans text-xs text-muted">
              {IS_MAC ? '⌘ K' : 'Ctrl K'}
            </kbd>
          </button>
          <NavLink
            to="/documents"
            onClick={afterNavigate}
            className={({ isActive }) =>
              cn(ITEM, isActive && 'bg-accent text-accent-ink hover:bg-accent')
            }
          >
            <Folder size={18} />
            Documents
            <span className="ml-auto rounded-[5px] bg-chip px-1.5 py-0.5 text-xs text-muted">
              {library.documents.length}
            </span>
          </NavLink>
          {isAdmin && (
            <NavLink
              to="/members"
              onClick={afterNavigate}
              className={({ isActive }) =>
                cn(ITEM, isActive && 'bg-accent text-accent-ink hover:bg-accent')
              }
            >
              <Users size={18} />
              Members
              <span className="ml-auto rounded-[5px] bg-chip px-1.5 py-0.5 text-xs text-muted">
                {members.length}
              </span>
            </NavLink>
          )}
          <nav
            aria-label="Chats"
            className="mt-4 min-h-0 flex-1 overflow-y-auto border-t border-line pb-4"
          >
            <ConversationList onNavigate={afterNavigate} />
          </nav>
          <Profile />
        </div>
      </aside>
    </>
  );
}

function Profile() {
  const { user, signOut } = useAuth();
  const { dark, toggle } = useTheme();
  const { workspace, isAdmin } = useWorkspace();
  const email = user?.email ?? '';
  return (
    <div className="flex items-center gap-2.5 border-t border-line px-1.5 py-[17px]">
      <span className="grid h-9 w-9 flex-none place-items-center rounded-full bg-accent font-semibold uppercase text-accent-ink">
        {email.slice(0, 2)}
      </span>
      <div className="min-w-0">
        <div className="truncate" title={email}>
          {email}
        </div>
        <div
          className="mt-0.5 flex text-[13px] text-muted"
          title={workspace.name}
        >
          <span className="truncate">{workspace.name}</span>
          <span className="flex-none whitespace-pre">
            {isAdmin ? ' · Admin' : ' · User'}
          </span>
        </div>
      </div>
      <div className="ml-auto">
        <Popover label="Settings" trigger={<Settings size={18} />}>
          {(close) => (
            <>
              <MenuItem
                icon={dark ? <Sun size={16} /> : <Moon size={16} />}
                onClick={() => {
                  toggle();
                  close();
                }}
              >
                {dark ? 'Light mode' : 'Dark mode'}
              </MenuItem>
              <MenuItem
                icon={<LogOut size={16} />}
                onClick={() => {
                  close();
                  void signOut();
                }}
              >
                Sign out
              </MenuItem>
            </>
          )}
        </Popover>
      </div>
    </div>
  );
}
