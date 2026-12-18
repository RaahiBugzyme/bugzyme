export function RaahiWordmark({ label = 'MaiBee', className = '' }: { label?: string; className?: string }) {
  return <span className={`raahi-script-wordmark ${className}`.trim()} aria-label="MaiBee">{label}</span>
}
