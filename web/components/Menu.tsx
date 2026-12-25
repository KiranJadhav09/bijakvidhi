'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

const PAGES = [
  ['/demo/', 'Demo'],
  ['/results/', 'Results'],
  ['/how-it-works/', 'How it works'],
  ['/case-study/', 'Case study'],
];

export function Menu() {
  const path = usePathname();
  return (
    <nav aria-label="Pages" className="flex flex-wrap gap-x-4 text-[15px] sm:ml-auto sm:text-base sm:gap-x-6">
      {PAGES.map(([to, name]) => (
        <Link
          key={to}
          href={to}
          aria-current={path === to ? 'page' : undefined}
          className="flex min-h-11 items-center decoration-teal decoration-2 underline-offset-8 hover:underline aria-[current=page]:underline"
        >
          {name}
        </Link>
      ))}
    </nav>
  );
}
