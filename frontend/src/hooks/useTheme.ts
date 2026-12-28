import { useSyncExternalStore } from 'react';

// The class on <html> is the single source of truth. index.html sets it before
// the first paint.
const listeners = new Set<() => void>();
const root = document.documentElement;
const isDark = () => root.classList.contains('dark');

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function toggle() {
  root.classList.add('theme-switching');
  root.classList.toggle('dark');
  window.setTimeout(() => root.classList.remove('theme-switching'), 250);
  try {
    localStorage.setItem('theme', isDark() ? 'dark' : 'light');
  } catch {
    // Storage is blocked: the choice lasts until the page reloads.
  }
  listeners.forEach((listener) => listener());
}

export function useTheme() {
  return { dark: useSyncExternalStore(subscribe, isDark), toggle };
}
