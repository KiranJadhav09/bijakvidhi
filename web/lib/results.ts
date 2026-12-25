import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/** Read a saved results file while the site is built, so no number is typed by hand. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const read = (name: string): any => JSON.parse(readFileSync(join(process.cwd(), '../results', `${name}.json`), 'utf8'));

export const first = read('locked_test');
export const second = read('second_sealed_test');
export const attacks = read('attacks').summary;
export const official = read('official_cases');
export const confidence: { group: string; columns: number; average_confidence: number; share_right: number }[] =
  read('confidence_chart');

export const percent = (share: number, digits = 0) => `${(share * 100).toFixed(digits)}%`;
/** Both agent tests of one sealed test together. */
export function agent(test: typeof first, method = 'agent') {
  const parts = ['one country', 'two countries'].map((k) => test.repair[k][method]);
  const add = (key: string) => parts.reduce((sum, part) => sum + part[key], 0);
  return { right: add('right'), wrong: add('wrong'), repairable: add('repairable') };
}
