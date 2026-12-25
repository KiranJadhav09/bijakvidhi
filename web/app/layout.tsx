import type { Metadata } from 'next';
import localFont from 'next/font/local';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { Menu } from '@/components/Menu';
import './globals.css';

const caslon = localFont({ src: './fonts/LibreCaslonText.woff2', variable: '--font-caslon' });
const inter = localFont({ src: './fonts/Inter.woff2', weight: '400 700', variable: '--font-inter' });

export const metadata: Metadata = {
  title: { default: 'BijakVidhi: messy exports to valid e-invoices', template: '%s | BijakVidhi' },
  description:
    'A portfolio project that turns a messy accounting export into European e-invoices, checks the official rules and asks a person when it is not sure.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${caslon.variable} ${inter.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a href="#main" className="btn absolute left-4 top-[-80px] z-10 focus:top-4">Skip to content</a>
        <header className="wrap flex flex-wrap items-center gap-x-7 py-3">
          <Link href="/" className="flex min-h-11 items-center font-serif text-[22px]">BijakVidhi</Link>
          <Menu />
        </header>
        <main id="main" className="flex-1">{children}</main>
        <footer className="mt-16 border-t border-line py-8 text-sm text-soft">
          <p className="wrap">
            A portfolio project. All customers are invented, delivery is a mock and the demo is a recorded run.
            Not tax or legal advice.{' '}
            <a className="underline underline-offset-4" href="/licences.txt">Sources and licences</a>
          </p>
        </footer>
      </body>
    </html>
  );
}
