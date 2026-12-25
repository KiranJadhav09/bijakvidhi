'use client';
import { useEffect, useRef, useState, type ReactNode } from 'react';

export type Thread = { from: string; to: string; bad?: boolean; wide?: boolean }; // wide: only drawn when there is room

/** Draws a curve between elements inside it, found by their data-end name. */
export function Threads({ links, down = false, children, className }: {
  links: Thread[];
  down?: boolean; // always draw from top to bottom
  children: ReactNode;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [paths, setPaths] = useState<{ d: string; bad?: boolean; id: string }[]>([]);

  useEffect(() => {
    const area = box.current!;
    const draw = () => {
      const home = area.getBoundingClientRect();
      const place = (name: string) => area.querySelector(`[data-end="${name}"]`)?.getBoundingClientRect();
      setPaths(
        links.flatMap(({ from, to, bad, wide }) => {
          if (wide && !matchMedia('(min-width: 768px)').matches) return []; // same width as the md: layout
          const a = place(from), b = place(to);
          if (!a || !b) return [];
          const id = `${from}-${to}`;
          if (!down && b.left >= a.right) { // side by side
            const x = a.right - home.left, y = a.top + a.height / 2 - home.top;
            const X = b.left - home.left - 4, Y = b.top + b.height / 2 - home.top, m = (x + X) / 2;
            return [{ id, bad, d: `M${x} ${y}C${m} ${y} ${m} ${Y} ${X} ${Y}` }];
          }
          if (!down && b.top - a.bottom < 40) return []; // stacked closely: no thread needed
          const x = a.left + a.width / 2 - home.left, y = a.bottom - home.top + 2;
          const X = b.left + b.width / 2 - home.left, Y = b.top - home.top - 4, m = (y + Y) / 2;
          return [{ id, bad, d: `M${x} ${y}C${x} ${m} ${X} ${m} ${X} ${Y}` }];
        }),
      );
    };
    draw();
    const watch = new ResizeObserver(draw);
    watch.observe(area);
    document.fonts.ready.then(draw);
    return () => watch.disconnect();
  }, [links, down]);

  return (
    <div ref={box} className={`relative ${className ?? ''}`}>
      <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full">
        {paths.map((p) => (
          <path key={`${p.id}${p.bad ? '-bad' : ''}`} d={p.d} pathLength={1} className={`thread${p.bad ? ' bad' : ''}`} />
        ))}
      </svg>
      {children}
    </div>
  );
}
