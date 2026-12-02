/**
 * TAYERS işareti: bir yerleşimden (kor rengi nokta) güvenli bölgeye (açık halka) giden iki
 * bağımsız yol. Sistemin ölçtüğü şeyi çizer: bir yol kapanınca öbürü kalıyor mu?
 */
export function LogoMark({
  size = 32,
  title,
}: {
  readonly size?: number;
  readonly title?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
      focusable="false"
      className="logo-mark"
    >
      <rect width="32" height="32" rx="8" fill="var(--logo-tile)" />
      <g fill="none" stroke="var(--logo-route)" strokeWidth="2.4" strokeLinecap="round">
        <path d="M9.5 22.5V13.6a4 4 0 0 1 4-4h8.6" />
        <path d="M9.5 22.5h8.9a4 4 0 0 0 4-4V9.9" />
      </g>
      <circle
        cx="22.4"
        cy="9.6"
        r="3.3"
        fill="var(--logo-tile)"
        stroke="var(--logo-safe)"
        strokeWidth="2"
      />
      <circle
        cx="9.5"
        cy="22.5"
        r="3.6"
        fill="var(--logo-ember)"
        stroke="var(--logo-tile)"
        strokeWidth="1.3"
      />
    </svg>
  );
}

/** İşaret ve ad birlikte (üst bant). */
export function Logo() {
  return (
    <span className="brand">
      <LogoMark size={30} />
      <span className="brand-text">
        <span className="brand-name">TAYERS</span>
        <span className="brand-tagline">Tahliye Yolu Erişilebilirlik ve Risk Sistemi</span>
      </span>
    </span>
  );
}
