import type { Metadata } from 'next';
import { Threads } from '@/components/Threads';

export const metadata: Metadata = { title: 'How it works' };

const LANES = ['Code', 'Statistics', 'AI', 'Person'];
const STEPS: [string, number, string, string][] = [
  ['Read the file', 0, 'Opens the Excel or CSV export safely. Formulas are never run, and harmful files are refused.', 'read'],
  ['Suggest a field for each column', 2, 'A small language model on the same computer reads the column names and masked samples. Only values of up to three characters are shown as they are.', 'suggest'],
  ['Decide how sure that is', 1, 'Several signals become one probability. Below the limit, the column is marked for a person.', 'sure'],
  ['Repair what is left', 2, 'An agent with six small tools works on a draft copy. It can match a column or translate a word such as “Stunden”. It cannot approve, send or choose a VAT code.', 'repair'],
  ['Confirm the columns', 3, 'A person checks every match. The next file with the same columns needs no AI.', 'confirm'],
  ['Convert and calculate', 0, 'All arithmetic, dates and codes. If something is missing or does not add up, it asks.', 'convert'],
  ['Answer the questions', 3, 'Only a person can say which total is right.', 'answer'],
  ['Check the official rules', 0, 'The unmodified European rule files decide whether an invoice is valid.', 'rules'],
  ['Approve', 3, 'Nothing leaves without a named person.', 'approve'],
  ['Deliver', 0, 'To a mock network. Repeats use a fixed key, so nothing arrives twice.', 'deliver'],
];
const LINKS = STEPS.slice(1).map((step, i) => ({ from: STEPS[i][3], to: step[3] }));

export default function HowItWorks() {
  return (
    <div className="wrap">
      <h1 className="mt-6 max-w-[22ch] lg:mt-12">AI suggests, code checks, a person decides</h1>
      <p className="mt-4 max-w-[60ch] text-lg">
        Follow one file from top to bottom. The line shows who does each step. AI does two of the ten.
      </p>
      <Threads links={LINKS} down className="mt-10">
        <div aria-hidden="true" className="mb-2 hidden grid-cols-[420px_minmax(0,1fr)] text-soft md:grid">
          <div className="grid grid-cols-4 text-center">
            {LANES.map((lane) => <span key={lane}>{lane}</span>)}
          </div>
        </div>
        <ol>
          {STEPS.map(([name, lane, text, id]) => (
            <li key={id} className="grid grid-cols-[112px_minmax(0,1fr)] items-center gap-x-0 border-t border-line py-4 md:grid-cols-[420px_minmax(0,1fr)] md:py-5">
              <div aria-hidden="true" className="grid grid-cols-4 justify-items-center">
                <span
                  data-end={id}
                  style={{ gridColumn: lane + 1 }}
                  className={`size-5 rounded-full border-2 border-teal ${lane === 3 ? 'bg-teal' : 'bg-page'}`}
                />
              </div>
              <div className="pl-3 md:pl-8">
                <h2 className="text-xl">{name}</h2>
                <p className="text-sm font-semibold text-teal">{LANES[lane]}</p>
                <p className="mt-1 max-w-[56ch] text-[15px]">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </Threads>
      <section className="mt-14 grid gap-8 border-t border-line pt-10 md:grid-cols-[1fr_2fr]">
        <h2>If you ask why a rule failed</h2>
        <p className="max-w-[60ch]">
          The rule assistant searches the official rule texts first and must quote the words it relies on. Code checks
          that the quote is really in the source. If nothing fits, it says so. This method is called retrieval-augmented
          generation, or RAG.
        </p>
      </section>
    </div>
  );
}
