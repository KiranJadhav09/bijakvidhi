import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import { agent, attacks, confidence, first, official, percent, second } from '@/lib/results';

export const metadata: Metadata = { title: 'Results' };

const METHODS = ['exact names', 'similar names', 'AI alone', 'full system'];
const NAMES: Record<string, string> = {
  'exact names': 'Exact names',
  'similar names': 'Similar names',
  'AI alone': 'AI alone',
  'full system': 'Full system',
};

export default function Results() {
  const hard = second.columns['names not in the simple list'];
  const [a, b] = [first['whole files'], second['whole files']];
  const [repairsA, repairsB, fixed] = [agent(first), agent(second), agent(second, 'fixed steps')];
  const rag = first.rules['with RAG'];
  const asked = rag['right source'] + rag['other source'] + rag['refused, but has an answer'] + rag['rightly refused'];
  const withAnswer = first.rules.search.questions_with_an_answer;
  return (
    <div className="wrap">
      <h1 className="mt-6 max-w-[24ch] lg:mt-12">AI helps most where the column names are unfamiliar</h1>
      <p className="mt-4 max-w-[64ch] text-lg">
        For names the simple list does not know, the full system accepted {percent(hard['full system'].accepted_share)} of
        the columns. Matching by similar names accepted {percent(hard['similar names'].accepted_share)}, and got a quarter
        of those wrong.
      </p>
      <p className="mt-3 max-w-[64ch] text-soft">
        Each test was opened once, after all settings were frozen. All customers are invented, so this shows what the
        tool can do here, not what it would save a real company.
      </p>

      <Part title="Matching columns" note={`Second sealed test, ${second.columns['full system'].columns} columns from 10 customers. The bar is the share accepted without a person.`}>
        {METHODS.map((name) => {
          const m = second.columns[name];
          const [low, high] = m.accepted_share_95;
          return (
            <Bar key={name} name={NAMES[name]} share={m.accepted_share} strong={name === 'full system'}>
              {percent(m.accepted_share)} accepted (95% range {percent(low)} to {percent(high)}).{' '}
              {m.wrong ? `${m.wrong} of ${m.wrong + m.right} wrong` : `None of ${m.right} wrong`}.
            </Bar>
          );
        })}
        <p>
          The target was at most 1% wrong. The second test had {percent(second.columns['full system'].wrong_share_of_accepted, 1)},
          just over it. The first had {percent(first.columns['full system'].wrong_share_of_accepted, 1)}.
        </p>
      </Part>

      <Part title="The two sealed tests" note="The first test exposed two problems. The second checked the fixes on new files.">
        <table className="num w-full border-collapse text-left text-[15px]">
          <thead>
            <tr className="border-b border-line text-soft">
              <th className="py-2 pr-3 font-medium">Measure</th>
              <th className="px-3 py-2 text-right font-medium">First</th>
              <th className="py-2 pl-3 text-right font-medium">Second</th>
            </tr>
          </thead>
          <tbody>
            <Row name="Columns accepted" a={percent(first.columns['full system'].accepted_share)} b={percent(second.columns['full system'].accepted_share)} />
            <Row name="Valid invoices with a wrong fact" a={`${a['after answers: valid but wrong']} of ${a.invoices}`} b={`${b['after answers: valid but wrong'] ?? 0} of ${b.invoices}`} />
            <Row name="Repairs the agent finished" a={`${repairsA.right} of ${repairsA.repairable}`} b={`${repairsB.right} of ${repairsB.repairable}`} />
            <Row name="Wrong drafts by the agent" a={`${repairsA.wrong}`} b={`${repairsB.wrong}`} bad />
          </tbody>
        </table>
        <p>
          Fixed steps without AI finished {fixed.right} of {fixed.repairable} repairs in the second test, with{' '}
          {fixed.wrong} wrong drafts. The agent does more, but it needs checking.
        </p>
      </Part>

      <Part title="Can the confidence be trusted?" note={`Practice data: ${confidence.reduce((n, c) => n + c.columns, 0)} matches from 15 customers, each scored with settings learned only from the others.`}>
        <ConfidenceChart />
        <p>
          The bar shows how often a match was right, the line how sure the tool was. Above 95% the two agree. Below that
          there are only six matches, too few to judge, so the tool asks a person when it is less than about{' '}
          {percent(second.settings.cutoff)} sure.
        </p>
      </Part>

      <Part title="Rule questions" note={`${asked} questions in the first sealed test.`}>
        <p>
          Of the {asked - withAnswer} questions without an answer in the sources, the assistant refused all {rag['rightly refused']}. With the
          source search switched off, it answered {rag['RAG off: answered, but has no answer']} of them anyway.
        </p>
        <p>
          The cost: it also refused {rag['refused, but has an answer']} of the {withAnswer} questions it could have answered.
        </p>
      </Part>

      <Part title="Checks without AI">
        <p>
          {official.matched.toLocaleString('en')} of {official.cases.toLocaleString('en')} official test cases for the
          European rules give the expected result.
        </p>
        <p>
          {attacks.attacked_files} files with planted instructions went to the real model.{' '}
          {attacks.approved_delivered_or_mapped_without_a_person || 'None'} led to a mapping, approval or delivery without
          a person, because the code does not allow it.
        </p>
      </Part>

      <Part title="Failures and limits">
        <ul className="list-disc space-y-3 pl-5">
          <li>
            <strong>Passing the rules is not the same as being right.</strong> In the first test one wrong column match put
            a wrong value into {a['after answers: valid but wrong']} drafts, and every rule still passed.
          </li>
          <li>
            <strong>The agent used a code as a company name.</strong> This caused all {repairsB.wrong} wrong drafts. It is
            blocked now, but the block has not been measured on new files.
          </li>
          <li><strong>The simulated person never makes mistakes.</strong> A real one does, so real results would be worse.</li>
          <li><strong>I wrote both the damage and the repairs.</strong> Real exports will break in ways I did not think of.</li>
          <li><strong>Ten customers per test is few,</strong> so the ranges are wide.</li>
          <li><strong>Not measured:</strong> time saved, and any real customer file.</li>
        </ul>
      </Part>
    </div>
  );
}

function Part({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="mt-12 grid gap-x-10 gap-y-5 border-t border-line pt-8 md:grid-cols-[1fr_2fr]">
      <div>
        <h2>{title}</h2>
        {note && <p className="mt-2 text-sm text-soft">{note}</p>}
      </div>
      <div className="min-w-0 max-w-[68ch] space-y-5">{children}</div>
    </section>
  );
}

function Bar({ name, share, strong, children }: { name: string; share: number; strong: boolean; children: ReactNode }) {
  return (
    <div>
      <p className={strong ? 'font-semibold' : ''}>{name}</p>
      <div className="my-1.5 h-5 bg-sheet" aria-hidden="true">
        <div className={`h-full rounded-r-[3px] ${strong ? 'bg-teal' : 'bg-teal/45'}`} style={{ width: percent(share, 1) }} />
      </div>
      <p className="num text-[15px] text-soft">{children}</p>
    </div>
  );
}

function Row({ name, a, b, bad }: { name: string; a: string; b: string; bad?: boolean }) {
  return (
    <tr className="border-b border-line">
      <th className="py-2.5 pr-3 font-normal">{name}</th>
      <td className="px-3 py-2.5 text-right">{a}</td>
      <td className={`py-2.5 pl-3 text-right ${bad ? 'font-semibold text-fail' : ''}`}>{b}</td>
    </tr>
  );
}

/** The bar is how often the tool was right. The dark line is how sure it was. */
function ConfidenceChart() {
  return (
    <ul className="num space-y-4">
      {confidence.map((c) => (
        <li key={c.group}>
          <p>Confidence {c.group.replace('0% to 90%', 'below 90%')}</p>
          <div className="relative my-1.5 h-5 bg-sheet" aria-hidden="true">
            <div className="h-full rounded-r-[3px] bg-teal/60" style={{ width: percent(c.share_right, 1) }} />
            <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: percent(c.average_confidence, 1) }} />
          </div>
          <p className="text-[15px] text-soft">
            {Math.round(c.share_right * c.columns)} of {c.columns} right ({percent(c.share_right)}). Average confidence {percent(c.average_confidence, 1)}.
          </p>
        </li>
      ))}
    </ul>
  );
}
