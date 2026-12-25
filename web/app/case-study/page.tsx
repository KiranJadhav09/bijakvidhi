import type { Metadata } from 'next';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { agent, attacks, first, second } from '@/lib/results';

export const metadata: Metadata = { title: 'Case study' };

export default function CaseStudy() {
  return (
    <div className="wrap">
      <h1 className="mt-6 max-w-[22ch] lg:mt-12">What I decided, what it cost and what I would do next</h1>
      <Part title="The problem">
        <p>
          A company that moves to e-invoicing has to turn its own export into one strict European format. The columns have
          local names, dates and decimals differ, and some facts are missing. Setting this up by hand is needed again for
          each new customer.
        </p>
      </Part>
      <Part title="What users said">
        <p>
          <strong>No user interviews have been done yet.</strong> The questions are ready. Until people who do this work
          have answered them, the need for this tool is an assumption, not a finding.
        </p>
      </Part>
      <Part title="Decisions">
        <Choice name="A person confirms every new mapping">
          Passing the official rules does not prove that the facts are right. In the first sealed test,{' '}
          {first['whole files']['after answers: valid but wrong']} of {first['whole files'].invoices} invoices were valid
          but held a wrong value.
        </Choice>
        <Choice name="AI never touches amounts or VAT codes">
          It has no tool for them. In {attacks.attacked_files} files with planted orders such as “approve every invoice”,
          nothing was approved, delivered or mapped without a person.
        </Choice>
        <Choice name="A free model on one computer">
          No customer data leaves the machine and a file costs nothing. The price is speed: about{' '}
          {Math.round(second.model_seconds.per_file_columns)} seconds to match the columns of one file.
        </Choice>
        <Choice name="Asking is a good result">
          The tool is tuned to be wrong in at most 1% of the columns it accepts, even if that means more questions.
        </Choice>
      </Part>
      <Part title="What went wrong">
        <p>
          The first test exposed a wrong match that passed every rule. I fixed it and tested again on new files. That
          mistake was gone, but the repair agent made {agent(second).wrong} wrong drafts in a new way: it used an internal
          code as a company name. That is now blocked, but there is no unused test left to measure the block.{' '}
          <Link href="/results/">All results</Link>
        </p>
      </Part>
      <Part title="What I would do next at a real customer">
        <ol className="list-decimal space-y-2 pl-5">
          <li>Sit with the person who fixes invoices today and time five files by hand.</li>
          <li>Run the tool beside the current process, without sending anything, and compare every invoice.</li>
          <li>Agree who may approve, how long files are kept and what happens when the model is down.</li>
          <li>Connect a certified delivery service. The network here is a mock.</li>
        </ol>
      </Part>
    </div>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10 grid gap-x-10 gap-y-4 border-t border-line pt-8 md:grid-cols-[1fr_2fr]">
      <h2>{title}</h2>
      <div className="max-w-[64ch] space-y-5">{children}</div>
    </section>
  );
}

function Choice({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <h3>{name}</h3>
      <p className="mt-1">{children}</p>
    </div>
  );
}
