import type { ReactElement, SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function base(props: IconProps, children: ReactElement | ReactElement[]): ReactElement {
  return (
    <svg
      viewBox="0 0 24 24"
      width="24"
      height="24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {children}
    </svg>
  );
}

/** Approved icon map: catalog entries reference these keys, never raw markup. */
const ICONS: Record<string, (props: IconProps) => ReactElement> = {
  home: (p) => base(p, [<path key="a" d="M4 11 12 4l8 7" />, <path key="b" d="M6 10v10h12V10" />]),
  inventory: (p) =>
    base(p, [
      <rect key="a" x="4" y="4" width="16" height="16" rx="2" />,
      <path key="b" d="M4 10h16M4 15h16" />,
    ]),
  shopping: (p) =>
    base(p, [<path key="a" d="M5 7h14l-1.5 11h-11z" />, <path key="b" d="M9 7a3 3 0 0 1 6 0" />]),
  recipes: (p) =>
    base(p, [
      <path key="a" d="M6 4h10a2 2 0 0 1 2 2v14H8a2 2 0 0 1-2-2z" />,
      <path key="b" d="M10 9h5M10 13h5" />,
    ]),
  insights: (p) => base(p, [<path key="a" d="M5 19V11M12 19V5M19 19v-6" />]),
  settings: (p) =>
    base(p, [
      <circle key="a" cx="12" cy="12" r="3" />,
      <path
        key="b"
        d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"
      />,
    ]),
  grid: (p) =>
    base(p, [
      <rect key="a" x="4" y="4" width="6" height="6" rx="1" />,
      <rect key="b" x="14" y="4" width="6" height="6" rx="1" />,
      <rect key="c" x="4" y="14" width="6" height="6" rx="1" />,
      <rect key="d" x="14" y="14" width="6" height="6" rx="1" />,
    ]),
  refrigerator: (p) =>
    base(p, [
      <rect key="a" x="6" y="3" width="12" height="18" rx="2" />,
      <path key="b" d="M6 10h12M9 6v2M9 13v3" />,
    ]),
  app: (p) => base(p, [<rect key="a" x="5" y="5" width="14" height="14" rx="3" />]),
  // Pizza slice: campus food finds.
  food: (p) =>
    base(p, [
      <path key="a" d="M4 7c5-3 11-3 16 0l-8 13z" />,
      <circle key="b" cx="10" cy="10" r="1" />,
      <circle key="c" cx="14" cy="11" r="1" />,
    ]),
};

export function Icon({ name, ...props }: IconProps & { name: string }): ReactElement {
  const render = ICONS[name] ?? ICONS.app;
  return render ? render(props) : <span aria-hidden="true" />;
}

export function CesiumMark(props: IconProps): ReactElement {
  return (
    <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false" {...props}>
      <rect width="24" height="24" rx="6" fill="var(--cs-accent)" />
      <circle
        cx="12"
        cy="12"
        r="5.5"
        fill="none"
        stroke="var(--cs-accent-contrast)"
        strokeWidth="2"
      />
      <circle cx="12" cy="12" r="1.7" fill="var(--cs-accent-contrast)" />
    </svg>
  );
}
