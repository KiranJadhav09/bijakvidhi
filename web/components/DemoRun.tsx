'use client';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { Demo, RuleAnswer } from '@/lib/demo';
import { Mark } from './Mark';
import { Threads } from './Threads';

const STAGES = ['Columns', 'Agent', 'Questions', 'Rules', 'Delivery'];
const COUNTRIES: Record<string, string> = { DE: 'Germany', NL: 'Netherlands', BE: 'Belgium', FR: 'France', IE: 'Ireland' };

export function DemoRun({ demos, questions }: { demos: Demo[]; questions: RuleAnswer[] }) {
  const [demo, setDemo] = useState<Demo | null>(null);
  const [stage, setStage] = useState(0);
  const [reached, setReached] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  useEffect(() => { // after a step, start reading at its heading
    if (moved.current) title.current?.focus();
  }, [demo, stage]);

  const go = (to: number) => { moved.current = true; setStage(to); setReached((r) => Math.max(r, to)); };
  const choose = (next: Demo | null) => { moved.current = true; setDemo(next); setStage(0); setReached(0); };

  if (!demo) {
    return (
      <>
        <h1 ref={title} tabIndex={-1} className="mt-6 max-w-[20ch] outline-none lg:mt-12">Choose a customer to set up</h1>
        <p className="mt-4 max-w-[60ch] text-lg">
          You play the person at the company who checks the tool. This is a recorded run: everything the tool, the AI and
          the rules answer here really happened.
        </p>
        <ul className="mt-8 border-t border-line">
          {demos.map((d) => (
            <li key={d.id} className="border-b border-line">
              <button type="button" onClick={() => choose(d)} className="group grid w-full gap-x-6 gap-y-1 py-5 text-left md:grid-cols-[1.2fr_2fr_auto] md:items-center">
                <span className="font-serif text-2xl group-hover:text-teal">{d.seller}</span>
                <span className="text-soft">
                  {COUNTRIES[d.country] ?? d.country}. {d.rows} rows, {d.columns.length} columns, such as{' '}
                  {d.columns.slice(0, 2).map((c) => `“${c.header}”`).join(' and ')}
                </span>
                <span className="font-semibold text-teal underline underline-offset-4">Start</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-soft">All three are invented practice customers. Their files were prepared for this demo and are not part of the test results.</p>
      </>
    );
  }

  const Stage = [Columns, Agent, Questions, Rules, Delivery][stage];
  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-1 border-b border-line pb-3">
        <p className="mr-auto"><strong>{demo.seller}</strong> <span className="text-soft">Recorded run</span></p>
        <button type="button" onClick={() => choose(null)} className="min-h-11 text-teal underline underline-offset-4">Change customer</button>
        <ol className="flex w-full flex-wrap gap-x-3.5 max-sm:text-[15px] sm:gap-x-5">
          {STAGES.map((name, i) => (
            <li key={name}>
              <button
                type="button"
                disabled={i > reached}
                aria-current={i === stage ? 'step' : undefined}
                onClick={() => go(i)}
                className="min-h-11 decoration-teal decoration-2 underline-offset-8 aria-[current=step]:font-semibold aria-[current=step]:underline"
              >
                {i < reached ? <span className="text-pass max-sm:sr-only">✓<span className="sr-only"> done</span> </span> : null}{name}
              </button>
            </li>
          ))}
        </ol>
      </div>
      <Stage
        key={`${demo.id}-${stage}`}
        demo={demo}
        questions={questions}
        done={stage < reached}
        next={() => (stage < 4 ? go(stage + 1) : choose(null))}
        heading={(text) => <h1 ref={title} tabIndex={-1} className="mt-7 max-w-[26ch] text-[clamp(28px,4vw,42px)] outline-none">{text}</h1>}
      />
    </>
  );
}

type StageProps = {
  demo: Demo; questions: RuleAnswer[]; done: boolean; next: () => void; heading: (text: string) => ReactNode;
};

function Columns({ demo, next, heading }: StageProps) {
  const [all, setAll] = useState(false);
  const sure = demo.columns.filter((c) => c.sure), unsure = demo.columns.filter((c) => !c.sure);
  const shown = useMemo(
    () => [...demo.columns.filter((c) => !c.sure), ...demo.columns.filter((c) => c.sure).slice(0, all ? undefined : 5)],
    [demo, all],
  );
  const links = useMemo(
    () => shown.filter((c) => c.field).map((c) => ({ from: `c-${demo.columns.indexOf(c)}`, to: `f-${demo.columns.indexOf(c)}` })),
    [demo, shown],
  );
  return (
    <>
      {heading(`The tool is sure about ${sure.length} of ${demo.columns.length} columns`)}
      <p className="mt-3 max-w-[62ch]">
        It read the column names and a few masked samples. Look first at the {unsure.length} it would not decide.
      </p>
      <Threads links={links} className="mt-6">
        <div aria-hidden="true" className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-x-10 pb-2 text-sm text-soft md:gap-x-32">
          <span>Column in the export</span><span>Field on the invoice</span>
        </div>
        <ul>
          {shown.map((c) => {
            const id = demo.columns.indexOf(c);
            return (
              <li key={id} className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] items-center gap-x-10 border-t border-line md:gap-x-32">
                <div data-end={`c-${id}`} className="my-1.5 bg-sheet px-2.5 py-2 max-sm:text-[15px]">
                  <p className="break-words font-medium">{c.header}</p>
                  <p className="num truncate text-sm text-soft">{c.samples.join(', ') || 'empty'}</p>
                </div>
                <div data-end={`f-${id}`} className="py-2">
                  <p className={c.field ? 'font-serif text-lg leading-snug' : 'text-soft'}>{c.field || 'No suggestion'}</p>
                  <p className="text-sm"><Mark kind={c.sure ? 'pass' : 'review'}>{c.sure ? 'Sure' : 'Asks you'}</Mark></p>
                </div>
              </li>
            );
          })}
        </ul>
      </Threads>
      <Actions>
        <button type="button" className="btn" onClick={next}>Let the agent try the rest</button>
        <button type="button" className="btn-plain" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show fewer columns' : `Show all ${demo.columns.length} columns`}
        </button>
      </Actions>
    </>
  );
}

function Agent({ demo, done, next, heading }: StageProps) {
  const [count, setCount] = useState(done ? demo.steps.length : 0);
  const [playing, setPlaying] = useState(false);
  const finished = count >= demo.steps.length;
  useEffect(() => {
    if (!playing || finished) return;
    const timer = setTimeout(() => setCount(count + 1), 1100);
    return () => clearTimeout(timer);
  }, [playing, count, finished]);
  return (
    <>
      {heading('The agent works on a draft copy')}
      <p className="mt-3 max-w-[62ch]">
        It has six small tools. None of them can approve, send, delete or choose a VAT code.
      </p>
      <ol className="mt-6 max-w-[820px] border-t border-line" aria-live="polite">
        {demo.steps.slice(0, count).map((s, i) => (
          <li key={i} className="grid gap-x-5 border-b border-line py-3 md:grid-cols-[1fr_190px]">
            <span className="break-words">{s.text}</span>
            <span className="text-sm md:text-right">
              {s.blocked ? <Mark kind="fail">Blocked</Mark> : s.left !== undefined ? <span className="text-soft">{s.left} kinds of problem left</span> : null}
            </span>
          </li>
        ))}
      </ol>
      {!finished && count === 0 && !playing && <p className="py-4 text-soft">Nothing has been tried yet.</p>}
      {finished && (
        <div className="mt-6 max-w-[62ch]">
          <h2>Then the person checks every column</h2>
          {demo.corrected.length ? (
            <ul className="mt-2 space-y-1">
              {demo.corrected.map((c) => (
                <li key={c.header}>
                  “{c.header}” {c.field ? `is set to ${c.field}` : 'is set to no field'}. {c.had ? `The draft said ${c.had}.` : 'The agent had left it open.'}
                </li>
              ))}
            </ul>
          ) : <p className="mt-2">Nothing had to be corrected this time.</p>}
        </div>
      )}
      <Actions>
        {finished ? (
          <button type="button" className="btn" onClick={next}>Confirm the columns</button>
        ) : (
          <>
            <button type="button" className="btn" onClick={() => setPlaying(!playing)}>{playing ? 'Pause' : 'Watch the agent'}</button>
            <button type="button" className="btn-plain" onClick={() => { setPlaying(false); setCount(count + 1); }}>One step</button>
            <button type="button" className="btn-plain" onClick={() => { setPlaying(false); setCount(demo.steps.length); }}>Skip to the end</button>
          </>
        )}
      </Actions>
      <p className="mt-3 text-sm text-soft">In the real run, matching and repair took {Math.round(demo.seconds)} seconds on a laptop.</p>
    </>
  );
}

function Questions({ demo, done, next, heading }: StageProps) {
  const [given, setGiven] = useState(done ? demo.questions.length : 0);
  const left = demo.questions.length - given;
  return (
    <>
      {heading(left ? `${left} question${left > 1 ? 's' : ''} only a person can answer` : 'Every question is answered')}
      <p className="mt-3 max-w-[62ch]">
        The program found these by itself, without AI. The answers are the ones given in the recorded run.
      </p>
      <ol className="mt-6 border-t border-line">
        {demo.questions.map((q, i) => (
          <li key={i} className="grid gap-x-8 gap-y-3 border-b border-line py-5 md:grid-cols-[1.4fr_1fr]">
            <div>
              <p className="text-sm text-soft">Invoice {q.invoice}</p>
              <p className="font-serif text-xl leading-snug">{q.message}</p>
              <p className="mt-2 text-sm text-soft"><strong className="text-ink">{q.rule}</strong> {q.ruleText}</p>
            </div>
            <div className="self-center md:justify-self-end">
              {i < given ? (
                <Mark kind="pass">You answered {q.answer}</Mark>
              ) : (
                <button type="button" className="btn" disabled={i > given} onClick={() => setGiven(given + 1)}>Answer {q.answer}</button>
              )}
            </div>
          </li>
        ))}
      </ol>
      <Actions><button type="button" className="btn" disabled={left > 0} onClick={next}>Check the official rules</button></Actions>
    </>
  );
}

function Rules({ demo, questions, next, heading }: StageProps) {
  const [asked, setAsked] = useState<number | null>(null);
  const reply = asked === null ? null : questions[asked];
  return (
    <>
      {heading(`All ${demo.invoices.length} invoices pass the official rules`)}
      <p className="mt-3 max-w-[62ch]">Passing does not prove that the facts are right. Open an invoice to see everything that was changed in it.</p>
      <ul className="mt-6 border-t border-line">
        {demo.invoices.map((i) => (
          <li key={i.number} className="border-b border-line">
            <details>
              <summary className="grid min-h-12 cursor-pointer grid-cols-[1fr_auto] items-center gap-x-5 py-2.5 md:grid-cols-[180px_1fr_150px_90px]">
                <span className="num font-medium">{i.number}</span>
                <span className="text-soft max-md:order-3">{i.buyer}</span>
                <span className="num text-right max-md:order-4">{i.total}</span>
                <span className="text-right"><Mark kind="pass">Passes</Mark></span>
              </summary>
              {i.changes.length ? (
                <ul className="num space-y-1 pb-4 text-[15px] md:pl-[200px]">
                  {i.changes.map((c, n) => (
                    <li key={n}>{c.what}{c.after && <>: {c.before ? <s className="text-soft">{c.before}</s> : <span className="text-soft">empty</span>} → <strong>{c.after}</strong></>}</li>
                  ))}
                </ul>
              ) : <p className="pb-4 text-[15px] md:pl-[200px]">Nothing was changed.</p>}
            </details>
          </li>
        ))}
      </ul>
      <section className="mt-10 grid gap-x-10 gap-y-5 md:grid-cols-2">
        <div>
          <h2>Ask about a rule</h2>
          <ul className="mt-3">
            {questions.map((q, i) => (
              <li key={q.question}>
                <button type="button" aria-pressed={asked === i} onClick={() => setAsked(i)} className="min-h-11 py-1.5 text-left text-teal underline underline-offset-4 aria-pressed:font-semibold">{q.question}</button>
              </li>
            ))}
          </ul>
        </div>
        <div aria-live="polite" className="bg-sheet p-5">
          {reply ? (
            <>
              <p className="text-sm text-soft">{reply.covered ? 'Written by AI from the source below' : 'Refused: no source fits'}</p>
              <p className="mt-1">{reply.text}</p>
              {reply.sources.map((s) => (
                <blockquote key={s.id} className="mt-4 border-t border-line pt-3 text-[15px]"><strong>{s.id}</strong> {s.text}</blockquote>
              ))}
            </>
          ) : <p className="text-soft">Choose a question. The answer appears here with the official text it is based on.</p>}
        </div>
      </section>
      <Actions><button type="button" className="btn" onClick={next}>Go to approval</button></Actions>
    </>
  );
}

function Delivery({ demo, next, heading }: StageProps) {
  const [approved, setApproved] = useState(false);
  return (
    <>
      {heading(approved ? 'Sent to the mock network' : 'Nothing leaves without your approval')}
      <p className="mt-3 max-w-[62ch]">
        {approved
          ? 'The mock network fails on purpose now and then. Every repeat carries the same key, so no invoice can arrive twice.'
          : `You approve ${demo.invoices.length} invoices by name. After that they cannot be changed, and the official rules run once more.`}
      </p>
      {approved && (
        <ul className="mt-6 border-t border-line">
          {demo.invoices.map((i) => (
            <li key={i.number} className="grid gap-x-6 border-b border-line py-2.5 md:grid-cols-[180px_1fr]">
              <span className="num font-medium">{i.number}</span>
              <span className="num space-y-0.5">
                {i.deliveries.map((d, n) => (
                  <span key={n} className="block break-words"><Mark kind={d.ok ? 'pass' : 'review'}>{d.ok ? 'Delivered' : 'Trying again'}</Mark> <span className="text-soft">{d.text}</span></span>
                ))}
              </span>
            </li>
          ))}
        </ul>
      )}
      <Actions>
        {approved ? (
          <>
            <a className="btn" href={`/invoices/${demo.download}`} download>Download one finished invoice</a>
            <button type="button" className="btn-plain" onClick={next}>Try another customer</button>
          </>
        ) : <button type="button" className="btn" onClick={() => setApproved(true)}>Approve {demo.invoices.length} invoices</button>}
      </Actions>
      {approved && <p className="mt-4 max-w-[62ch] text-sm text-soft">The audit trail of this file holds {demo.events} entries: who or what changed each value, from what, and to what.</p>}
    </>
  );
}

function Actions({ children }: { children: ReactNode }) {
  return <div className="mt-7 flex flex-wrap gap-3">{children}</div>;
}
