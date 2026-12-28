import { cn } from '../../lib/utils';

interface Props {
  label: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}

export function Switch({ label, checked, disabled, onChange }: Props) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        'h-6 w-11 flex-none rounded-full p-0.5 transition duration-150 disabled:opacity-60',
        checked ? 'bg-primary' : 'bg-[--faint]',
      )}
    >
      <span
        className={cn(
          'block h-5 w-5 rounded-full bg-white shadow transition duration-150',
          checked && 'translate-x-5',
        )}
      />
    </button>
  );
}
