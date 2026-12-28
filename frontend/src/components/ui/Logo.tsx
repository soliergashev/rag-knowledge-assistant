export function Logo({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" aria-hidden="true">
      <path fill="#2546d4" d="M2 10 16 3l14 7v13l-14 7L2 23Z" />
      <path fill="#6087ff" d="M2 10l14-8 14 8-14 8Z" />
      <path fill="#3e66fa" d="M2 10l14 8v12L2 23Z" />
      <path fill="white" d="m2 14 14 8 14-8v3l-14 8-14-8Z" />
    </svg>
  );
}
