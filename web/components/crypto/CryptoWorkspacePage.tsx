"use client"

import { useEffect, useState } from "react"
import { ArrowRight } from "lucide-react"
import Link from "next/link"
import CryptoTechnicalPanel from "./CryptoTechnicalPanel"
import CryptoPaperTerminal from "./CryptoPaperTerminal"
import CryptoAnalytics from "./CryptoAnalytics"
import CryptoRecommendation from "./CryptoRecommendation"
import CryptoMarkets from "./CryptoMarkets"
import CryptoResearch from "./CryptoResearch"
import CryptoBotPanel from "./CryptoBotPanel"
import CryptoTools from "./CryptoTools"
import CryptoBacktest from "./CryptoBacktest"
import CryptoNews from "./CryptoNews"

export default function CryptoWorkspacePage({mode}:{mode:string}) {
  const [symbol,setSymbol]=useState("BTCUSDT")
  useEffect(()=>{ const value=new URLSearchParams(window.location.search).get("symbol")?.toUpperCase(); if(value && /^[A-Z0-9]{3,20}USDT$/.test(value)) setSymbol(value) },[])
  if(mode==="markets") return <CryptoMarkets />
  if(mode==="analysis") return <div className="space-y-5"><Header title="Crypto Analysis" subtitle="Technical structure, multi-timeframe confirmation and performance" /><CryptoTechnicalPanel symbol={symbol}/><CryptoAnalytics/></div>
  if(mode==="research") return <CryptoResearch />
  if(mode==="recommendations") return <div className="space-y-5"><Header title="Crypto Recommendations" subtitle="Actionable multi-timeframe signals with entry, stop and target" /><CryptoRecommendation symbol={symbol}/></div>
  if(mode==="portfolio") return <div className="space-y-5"><Header title="Crypto Portfolio" subtitle="Persistent crypto paper portfolio and performance" /><CryptoPaperTerminal symbol={symbol}/><CryptoAnalytics/></div>
  if(mode==="trading") return <div className="space-y-5"><Header title="Crypto Trading" subtitle="Dedicated crypto paper-trading terminal" /><CryptoPaperTerminal symbol={symbol}/></div>
  if(mode==="bot") return <div className="space-y-5"><Header title="Crypto Auto Bot" subtitle="Multi-timeframe paper execution controls" /><CryptoBotPanel/><CryptoAnalytics/></div>
  if(mode==="backtesting") return <CryptoBacktest/>
  if(mode==="watchlists" || mode==="alerts" || mode==="settings" || mode==="risk") return <CryptoTools mode={mode}/>
  if(mode==="news") return <CryptoResearch/>
  return <CryptoTools mode="risk"/>
}

function Header({title,subtitle}:{title:string;subtitle:string}) {
 return <div className="flex flex-wrap items-end justify-between gap-3"><div><div className="tx-terminal-badge w-fit mb-3">CRYPTO ENGINE • 24/7</div><h1 className="text-3xl font-black">{title}</h1><p className="text-sm text-slate-500 mt-1">{subtitle}</p></div><Link href="/market-select" className="tx-tab">Market Hub <ArrowRight size={13}/></Link></div>
}
