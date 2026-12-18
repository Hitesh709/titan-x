"use client"

import { Activity, ShieldCheck } from "lucide-react"

export default function TitanXFusion({ symbol }: { symbol: string }) {
  return (
    <section className="glass-card p-5 border border-cyan-500/20 bg-cyan-500/[0.025]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Activity size={17} className="text-cyan-300" />
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">Titan X Fusion</h3>
            <span className="text-[9px] rounded-full border border-amber-500/25 px-2 py-0.5 text-amber-300">INTRADAY DATA UNAVAILABLE</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">Multi-timeframe confirmation requires 5m, 15m and 30m OHLCV candles.</p>
        </div>
        <div className="text-[9px] text-amber-300 uppercase tracking-widest">Signals disabled</div>
      </div>
      <div className="mt-4 rounded-lg border border-amber-500/20 bg-amber-500/5 p-4">
        <ShieldCheck size={18} className="inline mr-2 text-amber-300" />
        <span className="text-xs text-amber-200">
          TejHQ is configured for historical daily EOD data. It does not provide the intraday candles needed to calculate a valid {symbol} 5m / 15m / 30m Fusion signal. Fusion is paused to avoid showing unsupported or misleading BUY/SELL signals.
        </span>
      </div>
      <div className="mt-3 text-[10px] text-gray-500">
        Daily chart and EOD analysis can continue using TejHQ. Intraday Fusion can be re-enabled after an authorized intraday OHLCV provider is configured.
      </div>
    </section>
  )
}
