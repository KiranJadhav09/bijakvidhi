import Link from 'next/link';
import { InvoiceMap } from '@/components/InvoiceMap';
import { agent, percent, second } from '@/lib/results';

export default function Home() {
  const columns = second.columns['full system'], files = second['whole files'], repairs = agent(second);
  return (
    <>
      <div className="wrap">
        <h1 className="mb-4 mt-6 max-w-[19ch] lg:mt-12">From a messy export to an invoice the rules accept</h1>
        <p className="mb-6 max-w-[58ch] text-lg">
          Every accounting system names its columns differently. European e-invoices accept one form only. BijakVidhi
          matches the columns, checks the official rules, and asks a person when it isn’t sure.
        </p>
        <Link href="/demo/" className="btn">Try the two-minute demo</Link>
        <InvoiceMap />
      </div>
      <section className="mt-16 bg-teal py-12 text-on-teal">
        <div className="wrap">
          <h2 className="mb-6">Tested once on invented customers it had not seen</h2>
          <div className="grid gap-x-10 gap-y-7 md:grid-cols-3">
            <Figure value={percent(columns.accepted_share)}>
              of columns accepted without review. {percent(columns.wrong_share_of_accepted, 1)} of those were wrong, just
              over the 1% target.
            </Figure>
            <Figure value={`${files['after answers: right']} of ${files.invoices}`}>
              invoices right after a simulated person answered {files['questions answered']} questions. None passed the
              rules with a wrong fact.
            </Figure>
            <Figure value={`${repairs.wrong} wrong`}>
              drafts by the repair agent, which finished {repairs.right} of {repairs.repairable}. A person must confirm
              every draft.
            </Figure>
          </div>
          <Link href="/results/" className="mt-8 inline-flex min-h-11 items-center font-semibold underline underline-offset-4">
            See all results, including what failed
          </Link>
        </div>
      </section>
    </>
  );
}

function Figure({ value, children }: { value: string; children: React.ReactNode }) {
  return (
    <p>
      <span className="mb-2.5 block font-serif text-[clamp(36px,5vw,58px)] leading-none">{value}</span>
      {children}
    </p>
  );
}
