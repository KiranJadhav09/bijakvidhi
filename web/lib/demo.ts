import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/* The recordings are large. This keeps only what the demo page shows. */

export type Column = { header: string; samples: string[]; field: string; sure: boolean };
export type Step = { text: string; blocked: boolean; left?: number };
export type Question = { invoice: string; message: string; answer: string; rule: string; ruleText: string };
export type Change = { what: string; before: string; after: string };
export type Invoice = { number: string; buyer: string; total: string; changes: Change[]; deliveries: { ok: boolean; text: string }[] };
export type Demo = {
  id: string; seller: string; country: string; rows: number; seconds: number;
  columns: Column[]; steps: Step[]; corrected: { header: string; field: string; had: string }[];
  questions: Question[]; invoices: Invoice[]; events: number; download: string;
};
export type RuleAnswer = { question: string; covered: boolean; text: string; sources: { id: string; text: string }[] };

const FIELDS: Record<string, string> = {
  invoice_number: 'Invoice number', type_code: 'Document type', issue_date: 'Issue date', due_date: 'Due date',
  currency: 'Currency', buyer_reference: 'Buyer reference', order_reference: 'Order number', iban: 'Bank account',
  total_net: 'Total without VAT', total_tax: 'Total VAT', total_gross: 'Total with VAT',
  exemption_reason: 'Reason for no VAT', line_id: 'Line number', item_name: 'Item', item_code: 'Item code',
  quantity: 'Quantity', unit: 'Unit', unit_price: 'Unit price', line_net: 'Line amount', tax_category: 'VAT category',
  tax_rate: 'VAT rate', seller_name: 'Seller name', seller_vat: 'Seller VAT number', seller_street: 'Seller street',
  seller_city: 'Seller city', seller_postcode: 'Seller postcode', seller_country: 'Seller country',
  buyer_name: 'Buyer name', buyer_vat: 'Buyer VAT number', buyer_street: 'Buyer street', buyer_city: 'Buyer city',
  buyer_postcode: 'Buyer postcode', buyer_country: 'Buyer country',
};
const label = (fields: string[]) => fields.map((f) => FIELDS[f] ?? f).join(' + ');

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Raw = any;
const read = (name: string): Raw => JSON.parse(readFileSync(join(process.cwd(), 'data', `${name}.json`), 'utf8'));

function describe(step: Raw, headers: string[]): Step {
  const { tool, input, output, refused } = step;
  const left = typeof output === 'object' ? output.open_problems?.length : undefined;
  const column = headers[input.column];
  const text: Record<string, () => string> = {
    map_column: () => `Match the column “${column}” to ${FIELDS[input.field]}.`,
    translate_word: () => `Translate “${input.word}” to the official code ${input.code} (${FIELDS[input.field]}).`,
    show_column: () => `Look at masked samples of “${column}”${output.samples ? `: ${output.samples.slice(0, 3).join(', ')}` : ''}.`,
    look_up_rule: () => `Read the official text of rule ${input.rule}.`,
    run_check: () => `Run the official rules on the draft: ${output.finished_invoices ?? 0} invoices pass so far.`,
    ask_person: () => `Ask the person: “${input.question}”`,
  };
  return { text: text[tool]?.() ?? `Try a tool that does not exist: ${tool}.`, blocked: refused, left };
}

/** Repeated blocked questions become one line, so the visitor sees the loop without reading it all. */
function shorten(raw: Raw[], headers: string[]): Step[] {
  const steps: Step[] = [];
  let loop = 0;
  const close = () => {
    if (loop) steps.push({ text: `Ask ${loop} more question${loop > 1 ? 's' : ''}. One run may ask only five.`, blocked: true });
    loop = 0;
  };
  for (const step of raw) {
    if (step.refused && step.tool === 'ask_person') loop += 1;
    else { close(); steps.push(describe(step, headers)); }
  }
  close();
  return steps;
}

function load(name: string, rules: Record<string, string>): Demo {
  const d = read(name);
  const headers = d.columns.map((c: Raw) => c.header);
  const line = (text: string) => (text ? `, line ${text}` : '');
  return {
    id: d.id, seller: d.seller, country: d.country, rows: d.rows, seconds: d.seconds, download: d.download,
    events: d.events.length,
    columns: d.columns.map((c: Raw) => ({ header: c.header, samples: c.samples, field: label(c.fields), sure: c.sure })),
    steps: shorten(d.steps, headers),
    corrected: d.corrected_by_person.map((c: Raw) => ({ header: c.header, field: label(c.to), had: label(c.from) })),
    questions: d.answers.flat().map((q: Raw) => ({
      invoice: q.invoice + line(q.line), message: q.message, answer: q.value, rule: q.about, ruleText: rules[q.about] ?? '',
    })),
    invoices: d.invoices.map((i: Raw) => ({
      number: i.number, buyer: i.facts.buyer.name, total: `${i.facts.total_gross} ${i.facts.currency}`,
      changes: [
        ...i.issues.filter((q: Raw) => q.before !== q.suggestion || q.kind === 'duplicate row').map((q: Raw) => ({
          what: q.kind === 'duplicate row' ? 'Repeated row removed by the program' : `${FIELDS[q.field]}, by the program`,
          before: q.before, after: q.suggestion,
        })),
        ...d.answers.flat().filter((q: Raw) => q.invoice === i.number).map((q: Raw) => ({
          what: `${FIELDS[q.field]}, by the person`, before: q.before, after: q.value,
        })),
      ],
      deliveries: d.events
        .filter((e: Raw) => e.invoice === i.number && /deliver/.test(e.action))
        .map((e: Raw) => ({ ok: e.action.startsWith('delivered'), text: e.new })),
    })),
  };
}

export function loadAll() {
  const saved = read('rules');
  return {
    demos: ['c18', 'c14', 'c09'].map((name) => load(name, saved.rules)),
    questions: saved.questions as RuleAnswer[],
  };
}
