"use client"
import {useEffect,useState} from "react"
import {ExternalLink,RefreshCw} from "lucide-react"
import api from "@/lib/api"
type Article={title:string;summary:string;url:string;published_at:string;source:string}
export default function CryptoNews(){
 const [items,setItems]=useState<Article[]>([]),[error,setError]=useState(""),[loading,setLoading]=useState(true)
 const load=async()=>{setLoading(true);try{const data=await api.get<{articles:Article[]}>("/crypto-news");setItems(data.articles||[]);setError("")}catch(e){setError(e instanceof Error?e.message:"Crypto news unavailable")}finally{setLoading(false)}}
 useEffect(()=>{void load();const id=window.setInterval(()=>void load(),300000);return()=>window.clearInterval(id)},[])
 return <section className="space-y-5"><header className="flex flex-wrap justify-between gap-3"><div><div className="tx-terminal-badge w-fit">DIGITAL ASSET NEWS</div><h1 className="text-3xl font-black mt-3">Crypto News & Insights</h1><p className="text-sm text-slate-500 mt-1">Latest headlines from public crypto news RSS feeds.</p></div><button className="btn-primary text-xs" onClick={()=>void load()} disabled={loading}><RefreshCw size={13} className={loading?"animate-spin":""}/> Refresh</button></header>{error&&<div className="glass-card p-4 text-red-300">{error}</div>}{loading&&!items.length&&<div className="glass-card p-5 text-sm text-slate-500">Loading headlines…</div>}<div className="grid lg:grid-cols-2 gap-3">{items.map((item,index)=><article className="glass-card p-4" key={item.url+index}><div className="flex justify-between gap-2 text-[10px] text-cyan-300"><span>{item.source}</span><span className="text-slate-500">{item.published_at}</span></div><h2 className="font-semibold text-white mt-3">{item.title}</h2>{item.summary&&<p className="text-xs text-slate-400 mt-2">{item.summary}</p>}<a className="inline-flex items-center gap-2 text-xs text-cyan-300 mt-4" href={item.url} target="_blank" rel="noreferrer">Read source <ExternalLink size={12}/></a></article>)}</div></section>
}
