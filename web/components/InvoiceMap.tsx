'use client';
import { useMemo, useState } from 'react';
import { Mark } from './Mark';
import { Threads } from './Threads';

const RAW = [
  ['rechnungsnummer_a', 'INV-2026', 'number'],
  ['rechnungsnummer_b', '0351', 'number'],
  ['datum', '20/04/2026', 'date'],
  ['summe_netto', '1817,49', 'net'],
  ['mwst_gesamt', '345,20', 'vat'],
  ['gesamtbetrag', '2203,69', 'total'],
];
const FIELDS = [
  ['number', 'Invoice number', 'INV-2026-0351', 'BR-02'],
  ['date', 'Issue date', '2026-04-20', 'BR-03'],
  ['net', 'Total without VAT', '1,817.49', 'BR-CO-15'],
  ['vat', 'VAT', '345.20', 'BR-CO-15'],
  ['total', 'Total with VAT', '2,203.69', 'BR-CO-15'],
];
const RULES = [
  ['BR-02', 'An invoice needs a number'],
  ['BR-03', 'An invoice needs an issue date'],
  ['BR-CO-15', 'Total without VAT + VAT = total with VAT'],
];

export function InvoiceMap() {
  const [fixed, setFixed] = useState(false);
  const links = useMemo(
    () => [
      ...RAW.map(([name, , field]) => ({ from: name, to: field, bad: field === 'total' && !fixed })),
      ...FIELDS.map(([field, , , rule]) => ({ from: field, to: rule, wide: true, bad: field === 'total' && !fixed })),
    ],
    [fixed],
  );
  return (
    <section aria-label="One invoice, from the export to the official rules" className="mt-10 lg:mt-14">
      <Threads links={links}>
        <div className="grid grid-cols-[148px_minmax(0,1fr)] gap-11 md:block">
          <dl className="grid content-between bg-sheet md:grid-cols-6 md:border-y md:border-line">
            {RAW.map(([name, value]) => (
              <div key={name} data-end={name} className="border-b border-line px-2.5 py-2 last:border-b-0 md:border-b-0 md:border-l md:p-3 md:first:border-l-0">
                <dt className="break-words text-[13px] text-soft">{name}</dt>
                <dd className="num font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          <dl className="grid content-between md:mt-[92px] md:grid-cols-[2fr_1fr_1fr_1fr_1fr] md:text-center">
            {FIELDS.map(([id, name, value]) => (
              <div key={id} data-end={id} className="py-1.5 md:px-1">
                <dt className="text-[13px] text-soft">{name}</dt>
                <dd className={`num whitespace-nowrap font-serif text-[clamp(17px,2vw,25px)] leading-snug ${id === 'total' && !fixed ? 'text-fail' : ''}`}>
                  {id === 'total' && fixed ? '2,162.69' : value}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <ul className="mt-6 grid gap-x-5 gap-y-2 md:mt-[76px] md:grid-cols-[2fr_1fr_3fr]">
          {RULES.map(([id, text]) => {
            const bad = id === 'BR-CO-15' && !fixed;
            return (
              <li key={id} data-end={id} className={`border-t-2 px-1 py-2.5 text-[15px] ${bad ? 'border-fail' : 'border-pass'}`}>
                <Mark kind={bad ? 'fail' : 'pass'}>{bad ? 'Not met' : 'Met'}</Mark>
                <strong className="block">{id}</strong>
                {text}
              </li>
            );
          })}
        </ul>
      </Threads>
      <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3.5 border-y border-line py-4">
        <p aria-live="polite" className="flex-[1_1_360px]">
          {fixed ? (
            <><strong>All three rules are met.</strong> The total was changed by a person, and the audit trail keeps the old and the new value.</>
          ) : (
            <><strong>The program asks:</strong> 1,817.49 + 345.20 is 2,162.69, but the export says 2,203.69. Which total is right? It never decides this itself.</>
          )}
        </p>
        <button type="button" className={fixed ? 'btn-plain' : 'btn'} onClick={() => setFixed(!fixed)}>
          {fixed ? 'Show the export again' : 'Answer 2,162.69'}
        </button>
      </div>
      <p className="mt-3 text-sm text-soft">A practice invoice from an invented German customer. Column names and values are shown as exported.</p>
    </section>
  );
}
