import Link from 'next/link';

export default function NotFound() {
  return (
    <div className="wrap py-16">
      <h1>This page does not exist</h1>
      <p className="my-5">The address may be old or mistyped.</p>
      <Link href="/" className="btn">Go to the start page</Link>
    </div>
  );
}
