import { useEffect, useState } from "react";
import { ExternalLink, X } from "lucide-react";
import type { Asset } from "../types";

const scopes = { keep: "保持权限", tenant: "组织内可访问", public: "公开访问（需登录）" };
type Scope = keyof typeof scopes;
type State = { phase: string; token?: string; scope?: Scope; count?: number; title?: string;
  taskId?: string; stage?: string; started?: number; message?: string; url?: string; published?: string; app?: string };

export function MiaodaDialog({asset, close}: {asset: Asset; close: () => void}) {
  const [state, setState] = useState<State>({phase:"loading"});
  const [scope, setScope] = useState<Scope>("keep");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  async function send(action: string) {
    setError("");
    if (action !== "status") setState({phase:"busy", message:"正在创建发布任务…"});
    try {
      const result = await fetch("/api/reports/" + encodeURIComponent(asset.id) + "/miaoda", {
        signal: AbortSignal.timeout(12000), method:"POST", headers:{"Content-Type":"application/json","X-MineM-Publish":"1"},
        body: JSON.stringify({action, scope, token:state.token})
      });
      const data = await result.json();
      if (!data.ok) throw new Error(data.error || "读取发布状态失败");
      setState(data);
      if(action !== "status") { setEditing(false); setCopied(false); }
    } catch(e) {
      if (action === "status" && state.phase === "busy") {
        setState({...state, message:"连接暂时中断，正在重新查询任务…"});
      } else setError(e instanceof Error ? e.message : "请检查 MineM 连接");
    }
  }
  useEffect(() => {
    if (error || !["loading","busy"].includes(state.phase)) return;
    const timer = setTimeout(() => void send("status"), state.phase === "loading" ? 0 : 1200);
    return () => clearTimeout(timer);
  }, [state,error]);
  const ready = state.phase === "ready" && !editing;
  const busy = ["loading","busy"].includes(state.phase);
  return <div className="modal" role="dialog" aria-modal="true" aria-label="发布到妙搭">
    <button className="modal-mask" onClick={close} aria-label="关闭"/>
    <section className="modal-panel confirm-panel export-panel">
      <header><div><code>妙搭 · 独立应用</code><h2>{state.url ? "更新妙搭应用" : "发布到妙搭"}</h2><p>{state.title || asset.title}</p></div>
        <button className="icon-btn" onClick={close} aria-label="关闭"><X size={16}/></button></header>
      {state.url && !busy && <div className="export-progress"><strong>最近发布 · {new Date(state.published!).toLocaleString()}</strong>
        <small>{state.app}</small><a href={state.url} target="_blank" rel="noreferrer">打开线上汇报 <ExternalLink size={14}/></a>
        <button className="secondary" onClick={() => navigator.clipboard.writeText(state.url!).then(()=>setCopied(true)).catch(()=>setError("复制失败，请复制线上链接"))}>{copied?"已复制":"复制链接"}</button></div>}
      <div className="export-progress" aria-live="polite">
        {state.taskId && <small>发布任务 #{state.taskId.slice(0,8)} {state.started && " · " + new Date(state.started).toLocaleString()}</small>}
        {state.phase==="busy" && <><progress aria-label="发布任务执行中" style={{width:"100%"}}/>
          <small>打包 → 检查 → 系统确认 → 上传 → 等待部署</small></>}
        {state.message && <strong className={state.phase === "failed"?"error-text":""}>{state.message}</strong>}
        {error ? <><span className="error-text">{error}</span><button className="secondary" onClick={()=>void send("status")}>刷新状态</button></> :
        busy ? <small>{state.phase==="loading"?"正在读取应用信息…":"正在自动查询进度。关闭后可从「发布到妙搭」查看同一任务。"}</small> :
        ready ? <>
          <span>已检查 {state.count} 页 · {scopes[state.scope!]}</span>
          <small>将上传检查时的页面和依赖素材，{state.url?"替换线上版本":"发布到独立应用"}。不更新共享导航。</small>
          {state.scope==="public" && <strong className="error-text">公开访问可能让组织外人员看到汇报。</strong>}
          <button className="primary" onClick={()=>void send("publish")}>确认{state.scope==="public"?"公开":""}发布</button>
          <button className="secondary" onClick={()=>setEditing(true)}>调整并重新检查</button></> :
        <><label>应用访问范围 <select value={scope} onChange={e=>setScope(e.target.value as Scope)}>
          {Object.entries(scopes).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
          <small>{scope==="keep"?"已有应用沿用当前权限，新应用采用平台默认权限。":"发布时将修改整个应用的访问权限。"}仅发布已确认的可见页及依赖。检查通过后，请在 Mac 系统窗口确认，随后自动等待发布结果。</small>
          {scope==="public" && <strong className="error-text">组织外用户登录后也可能看到汇报。</strong>}
          <button className="primary" onClick={()=>void send("start")}>{state.url?"更新发布":"开始发布"}</button>
          <button className="secondary" onClick={()=>void send("prepare")}>仅检查，不发布</button></>}
      </div>
    </section>
  </div>;
}
