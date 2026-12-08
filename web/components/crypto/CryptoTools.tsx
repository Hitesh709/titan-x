"use client"
import {useEffect,useState} from "react"
import {Bell,Bookmark,Plus,ShieldCheck,Trash2} from "lucide-react"
import {useCryptoLivePrices} from "./CryptoLiveTicker"
import {api} from "@/lib/api"

const COINS=["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT","DOGEUSDT","ADAUSDT","AVAXUSDT"]
type Rule={id:string;symbol:string;direction:"above"|"below";price:number;fired:boolean;itemId?:number;watchlistId?:number}
type WatchItem={id:number;symbol:string}
type Watchlist={id:number;name:string;items?:WatchItem[]}
const LOCAL_WATCH="tx_crypto_watch", LOCAL_ALERTS="tx_crypto_alerts", LOCAL_SETTINGS="tx_crypto_settings"
const asRule=(a:any,item:WatchItem,watchlistId:number):Rule=>({id:String(a.id),symbol:item.symbol,direction:a.operator===">="?"above":"below",price:Number(a.threshold_value),fired:!!a.last_triggered_at,itemId:item.id,watchlistId})
export default function CryptoTools({mode}:{mode:"watchlists"|"alerts"|"settings"|"risk"}){
 const {prices,connected}=useCryptoLivePrices()
 const [ready,setReady]=useState(false),[watch,setWatch]=useState<string[]>(["BTCUSDT","ETHUSDT","SOLUSDT"]),[rules,setRules]=useState<Rule[]>([]),[symbol,setSymbol]=useState("BTCUSDT"),[direction,setDirection]=useState<"above"|"below">("above"),[target,setTarget]=useState(""),[defaultSymbol,setDefaultSymbol]=useState("BTCUSDT")
 const [capital,setCapital]=useState("10000"),[risk,setRisk]=useState("1"),[entry,setEntry]=useState(""),[stop,setStop]=useState("")
 const [storage,setStorage]=useState<"loading"|"account"|"local">("loading"),[message,setMessage]=useState("")
 const [watchlistId,setWatchlistId]=useState<number|null>(null),[itemIds,setItemIds]=useState<Record<string,number>>({})
 useEffect(()=>{
  let alive=true
  const load=async()=>{
   let localWatch=["BTCUSDT","ETHUSDT","SOLUSDT"],localRules:Rule[]=[]
   try{const w=localStorage.getItem(LOCAL_WATCH);const a=localStorage.getItem(LOCAL_ALERTS);const s=localStorage.getItem(LOCAL_SETTINGS);if(w)localWatch=JSON.parse(w);if(a)localRules=JSON.parse(a);if(s&&alive)setDefaultSymbol(JSON.parse(s).defaultSymbol||"BTCUSDT")}catch{}
   if(alive){setWatch(localWatch);setRules(localRules)}
   try{
    const listed=await api.get<{items:Watchlist[]}>("/watchlists?limit=200")
    let rows=listed.items||[]
    let wl=rows.find(x=>x.name==="Crypto")||rows[0]
    if(!wl){wl=await api.post<Watchlist>("/watchlists",{name:"Crypto",description:"Crypto market pairs",is_default:true})}
    let detail=await api.get<Watchlist>(`/watchlists/${wl.id}`)
    let items=detail.items||[]
    if(items.length===0&&localWatch.length){
     for(const pair of localWatch){try{await api.post(`/watchlists/${wl.id}/items`,{symbol:pair})}catch{}}
     detail=await api.get<Watchlist>(`/watchlists/${wl.id}`);items=detail.items||[]
    }
    const ids=Object.fromEntries(items.map((i:any)=>[i.symbol,i.id])) as Record<string,number>
    if(alive){setWatchlistId(wl.id);setItemIds(ids);setWatch(items.map((i:any)=>i.symbol))}
    try{const prefs=await api.get<Record<string,string>>("/preferences");if(alive&&prefs["crypto.default_symbol"]&&COINS.includes(prefs["crypto.default_symbol"]))setDefaultSymbol(prefs["crypto.default_symbol"])}catch{}
    const serverRules:Rule[]=[]
    for(const item of items){const alerts=await api.get<any[]>(`/watchlists/${wl.id}/alerts`);for(const a of alerts){if(a.watchlist_item_id===item.id)serverRules.push(asRule(a,item,wl.id))}}
    if(alive){setRules(serverRules);setStorage("account");setMessage("Synced with your account")}
   }catch{
    if(alive){setStorage("local");setMessage("Sign in to sync across devices")}
   }
   if(alive)setReady(true)
  }
  void load()
  return()=>{alive=false}
 },[])
 useEffect(()=>{if(!ready||storage!=="local")return;try{localStorage.setItem(LOCAL_WATCH,JSON.stringify(watch));localStorage.setItem(LOCAL_ALERTS,JSON.stringify(rules));localStorage.setItem(LOCAL_SETTINGS,JSON.stringify({defaultSymbol}))}catch{}},[ready,storage,watch,rules,defaultSymbol])
 useEffect(()=>{if(!ready)return;setRules(old=>old.map(rule=>{if(rule.fired)return rule;const live=prices[rule.symbol]?.price;if(!live)return rule;const hit=rule.direction==="above"?live>=rule.price:live<=rule.price;return hit?{...rule,fired:true}:rule}))},[prices,ready])
 const addPair=async()=>{
  if(watch.includes(symbol))return
  if(storage==="account"&&watchlistId){try{const item=await api.post<WatchItem>(`/watchlists/${watchlistId}/items`,{symbol});setItemIds(old=>({...old,[symbol]:item.id}));setWatch(old=>[...old,symbol]);setMessage("Pair saved to your account");return}catch{setMessage("Could not save pair to account");return}}
  setWatch(old=>[...old,symbol])
 }
 const removePair=async(pair:string)=>{
  if(storage==="account"&&watchlistId&&itemIds[pair]){try{await api.delete(`/watchlists/${watchlistId}/items/${itemIds[pair]}`)}catch{setMessage("Could not remove pair");return}}
  setWatch(old=>old.filter(x=>x!==pair));setItemIds(old=>{const next={...old};delete next[pair];return next})
 }
 const addRule=async()=>{
  const value=Number(target);if(!Number.isFinite(value)||value<=0)return
  if(storage==="account"&&watchlistId){
   let itemId=itemIds[symbol]
   if(!itemId){try{const item=await api.post<WatchItem>(`/watchlists/${watchlistId}/items`,{symbol});itemId=item.id;setItemIds(old=>({...old,[symbol]:itemId!}));setWatch(old=>old.includes(symbol)?old:[...old,symbol])}catch{setMessage("Add this pair to the watchlist first");return}}
   try{const saved=await api.post<any>(`/watchlists/${watchlistId}/alerts`,{item_id:itemId,alert_type:"price",operator:direction==="above"?">=":"<=",threshold_value:value});setRules(old=>[{id:String(saved.id),symbol,direction,price:value,fired:false,itemId,watchlistId},...old]);setTarget("");setMessage("Alert saved to your account");return}catch{setMessage("Could not save alert");return}
  }
  setRules(old=>[{id:crypto.randomUUID(),symbol,direction,price:value,fired:false},...old]);setTarget("")
 }
 const removeRule=async(rule:Rule)=>{
  if(storage==="account"&&rule.watchlistId){try{await api.delete(`/watchlists/${rule.watchlistId}/alerts/${rule.id}`)}catch{setMessage("Could not delete alert");return}}
  setRules(old=>old.filter(x=>x.id!==rule.id))
 }
 const changeDefault=async(value:string)=>{
  setDefaultSymbol(value)
  if(storage==="account"){try{await api.put(`/preferences/crypto.default_symbol?value=${encodeURIComponent(value)}`);setMessage("Preference saved to your account")}catch{setMessage("Preference could not be saved")}}
 }
 const riskCash=Math.max(0,Number(capital)||0)*Math.max(0,Number(risk)||0)/100
 const distance=Math.abs(Number(entry)-Number(stop)),quantity=distance>0?riskCash/distance:0,notional=quantity*(Number(entry)||0)
 const title=mode==="watchlists"?"Crypto Watchlists":mode==="alerts"?"Crypto Price Alerts":mode==="settings"?"Crypto Settings":"Crypto Risk Calculator"
 return <section className="space-y-5"><header><div className="tx-terminal-badge w-fit">CRYPTO MARKET DATA</div><h1 className="text-3xl font-black mt-3">{title}</h1><p className="text-sm text-slate-500 mt-1">{storage==="account"?"Your watchlists and alerts are saved to your account.":"Local browser mode; sign in to sync your tools across devices."}</p><p className="text-xs text-slate-500 mt-1">{message}</p></header>
 {mode==="watchlists"&&<div className="glass-card p-5"><div className="flex gap-2"><select className="tx-input" value={symbol} onChange={e=>setSymbol(e.target.value)}>{COINS.map(x=><option key={x}>{x}</option>)}</select><button className="btn-primary text-xs" onClick={()=>void addPair()}><Plus size={14}/> Add pair</button></div><div className="mt-4 divide-y divide-blue-900/20">{watch.map(pair=><div key={pair} className="flex gap-3 items-center py-3"><Bookmark size={15} className="text-cyan-300"/><b className="flex-1">{pair}</b><span>{prices[pair]?"$"+prices[pair].price.toLocaleString():"—"}</span><span className="text-xs">{prices[pair]?prices[pair].changePercent.toFixed(2)+"%":"Waiting"}</span><button onClick={()=>void removePair(pair)} aria-label="Remove pair"><Trash2 size={14}/></button></div>)}</div><p className="text-xs text-slate-500 mt-3">{connected?"Live stream connected":"Waiting for browser live stream"} · {storage==="account"?"Account synced":"Browser only"}</p></div>}
 {mode==="alerts"&&<div className="glass-card p-5"><div className="grid sm:grid-cols-4 gap-2"><select className="tx-input" value={symbol} onChange={e=>setSymbol(e.target.value)}>{COINS.map(x=><option key={x}>{x}</option>)}</select><select className="tx-input" value={direction} onChange={e=>setDirection(e.target.value as "above"|"below")}><option value="above">Price above</option><option value="below">Price below</option></select><input className="tx-input" type="number" min="0" placeholder="Target USDT price" value={target} onChange={e=>setTarget(e.target.value)}/><button className="btn-primary text-xs" onClick={()=>void addRule()}><Plus size={14}/> Add alert</button></div><div className="mt-4 space-y-2">{rules.map(rule=><div key={rule.id} className="tx-crypto-asset flex gap-3 items-center"><Bell size={15}/><b className="flex-1">{rule.symbol} {rule.direction} at USDT {rule.price}</b><span className={rule.fired?"text-emerald-300":"text-amber-300"}>{rule.fired?"TRIGGERED":"WAITING"}</span><button onClick={()=>void removeRule(rule)} aria-label="Delete alert"><Trash2 size={14}/></button></div>)}</div><p className="text-xs text-slate-500 mt-3">Alerts are stored with your account. Price checks and trigger status update while this page is open and live prices are arriving.</p></div>}
 {mode==="settings"&&<div className="glass-card p-5 max-w-xl"><label className="text-xs text-slate-400">Default crypto pair</label><select className="tx-input w-full mt-2" value={defaultSymbol} onChange={e=>void changeDefault(e.target.value)}>{COINS.map(x=><option key={x}>{x}</option>)}</select><p className="text-xs text-emerald-300 mt-3">{ready?(storage==="account"?"Account preference":"Saved in this browser"):"Loading preferences"}</p></div>}
 {mode==="risk"&&<div className="glass-card p-5 max-w-3xl"><div className="flex gap-2 items-center mb-4"><ShieldCheck size={17}/><b>Position sizing by stop distance</b></div><div className="grid sm:grid-cols-2 gap-3">{[["Account capital (USDT)",capital,setCapital],["Risk per trade (%)",risk,setRisk],["Entry price",entry,setEntry],["Stop-loss price",stop,setStop]].map(([label,value,setter])=><label key={String(label)} className="text-xs text-slate-400">{String(label)}<input className="tx-input w-full mt-1" type="number" min="0" step="any" value={String(value)} onChange={e=>(setter as (v:string)=>void)(e.target.value)}/></label>)}</div><div className="grid sm:grid-cols-3 gap-2 mt-5">{[["Risk amount",riskCash.toFixed(2)+" USDT"],["Quantity",quantity.toFixed(8)],["Notional",notional.toFixed(2)+" USDT"]].map(([label,value])=><div className="tx-crypto-asset" key={label}><small>{label}</small><b>{value}</b></div>)}</div><p className="text-xs text-slate-500 mt-3">Calculation only. Fees, slippage, leverage and price gaps are excluded.</p></div>}
 </section>
}
