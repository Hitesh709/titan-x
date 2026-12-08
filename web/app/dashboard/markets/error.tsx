"use client"

import Link from "next/link"

export default function MarketsError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  return (
    <section className="glass-card mx-auto my-8 max-w-2xl border border-amber-500/20 p-6 sm:p-8">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">TITAN X · Markets</p>
      <h2 className="mt-3 text-xl font-bold text-white">Market page could not load</h2>
      <p className="mt-2 text-sm leading-6 text-slate-400">
        The market view encountered a page error. Your account, watchlists and paper-trading records remain stored on the server.
      </p>
      {error?.digest && <p className="mt-3 text-xs text-slate-500">Error reference: {error.digest}</p>}
      <div className="mt-5 flex flex-wrap gap-3">
        <button type="button" onClick={() => reset()} className="rounded-lg bg-cyan-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-cyan-500">
          Retry Markets
        </button>
        <Link href="/dashboard" className="rounded-lg border border-slate-700 px-4 py-2.5 text-sm font-semibold text-slate-200 hover:bg-white/5">
          Back to Dashboard
        </Link>
      </div>
    </section>
  )
}
