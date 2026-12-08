"use client"
import {useEffect,useState} from "react"
import {useCryptoLivePrices} from "./CryptoLiveTicker"
const COINS=["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT","DOGEUSDT","ADAUSDT","AVAXUSDT"]
export default function CryptoTools({mode}:{mode:string}) {
 const {prices}=useCryptoLivePrices()
 const [items,setItems]=useState<string[]>(["BTCUSDT","ETHUSDT"])
 const [ready,setReady]=useState(false)
 useEffect(()=>{try{const value=localStorage.getItem("tx_crypto_watch");if(value)setItems(JSON.parse(value))}catch{}setReady(true)},[])
 useEffect(()=>{if(ready)localStorage.setItem("tx_crypto_watch",JSON.stringify(items))},[ready,items])
 return <section className="glass-card p-5"><h1 className="text-3xl font-black">{mode==="watchlists"?"Crypto Watchlists":mode}</h1>{items.map((symbol)=><div key={symbol} className="py-3">{symbol} {prices[symbol]?.price??"—"} <button onClick={()=>setItems(old=>old.filter(x=>x!==symbol))}>Remove</button></div>)}</section>
}
