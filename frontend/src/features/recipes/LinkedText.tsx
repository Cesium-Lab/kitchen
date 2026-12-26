import type { ReactElement, ReactNode } from "react";

// http(s) only; trailing punctuation stays outside the link.
const URL_RE = /https?:\/\/[^\s<>"']+[^\s<>"'.,;:!?)\]]/g;

/** Plain text with any http(s) URLs turned into links that open in a new tab. React
 * escapes the text, and only http/https URLs ever become hrefs. */
export function LinkedText({
  text,
  className,
}: {
  text: string;
  className?: string;
}): ReactElement {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(URL_RE)) {
    const url = match[0];
    const start = match.index;
    if (start > last) parts.push(text.slice(last, start));
    parts.push(
      <a
        key={`${String(start)}-${url}`}
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="break-all text-accent underline"
      >
        {url}
      </a>,
    );
    last = start + url.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <p className={className}>{parts}</p>;
}
