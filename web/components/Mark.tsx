import type { ReactNode } from 'react';

const KINDS = {
  pass: ['✓', 'text-pass'],
  review: ['?', 'text-review'],
  fail: ['✕', 'text-fail'],
} as const;

/** A state always has a colour, a sign and a word, so colour is never the only hint. */
export function Mark({ kind, children }: { kind: keyof typeof KINDS; children: ReactNode }) {
  const [sign, color] = KINDS[kind];
  return (
    <span className={`font-semibold ${color}`}>
      <span aria-hidden="true">{sign} </span>
      {children}
    </span>
  );
}
