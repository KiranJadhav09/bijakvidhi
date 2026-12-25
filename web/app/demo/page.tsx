import type { Metadata } from 'next';
import { DemoRun } from '@/components/DemoRun';
import { loadAll } from '@/lib/demo';

export const metadata: Metadata = { title: 'Demo' };

export default function DemoPage() {
  return (
    <div className="wrap">
      <DemoRun {...loadAll()} />
    </div>
  );
}
