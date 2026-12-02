"use client";

// A controlled disclosure block: a full-width header button with a chevron,
// and the body rendered only while open. Controlled (not <details>) so a page
// can open sections programmatically — e.g. a jump link that opens its target,
// or "expand all".

export function Chevron({ open, rtl, size = 14 }: { open: boolean; rtl?: boolean; size?: number }) {
  return (
    <svg
      width={size} height={size} viewBox="0 0 16 16" aria-hidden="true"
      style={{
        flexShrink: 0,
        transition: "transform 0.15s ease",
        // Points down when open; toward the reading direction when closed.
        transform: open ? "none" : `rotate(${rtl ? 90 : -90}deg)`,
      }}
    >
      <path d="M3.5 6l4.5 4.5L12.5 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Collapsible({
  open, onToggle, header, children, rtl, id, className, style, headerStyle,
}: {
  open: boolean;
  onToggle: () => void;
  header: React.ReactNode;
  children: React.ReactNode;
  rtl?: boolean;
  id?: string;
  className?: string;
  style?: React.CSSProperties;
  headerStyle?: React.CSSProperties;
}) {
  return (
    <div id={id} className={className} style={style} dir={rtl ? "rtl" : "ltr"}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="w-full flex items-center gap-3"
        style={{ background: "none", border: "none", cursor: "pointer", padding: 0, textAlign: "start", color: "inherit", ...headerStyle }}
      >
        <Chevron open={open} rtl={rtl} />
        <div style={{ flex: 1, minWidth: 0 }}>{header}</div>
      </button>
      {open && children}
    </div>
  );
}
