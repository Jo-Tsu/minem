import { useEffect, useState } from "react";
import { api } from "../api";

type Page = { id: string; title: string; previewUrl: string };
type Fields = { revision: string; fields: { id: number; text: string }[]; images: {id: number; name: string}[] };

export function ReportPageEditor({ reportId, page, saved }: {
  reportId: string; page: Page; saved: (id: string) => void;
}) {
  const url = `/api/reports/${encodeURIComponent(reportId)}/pages/${encodeURIComponent(page.id)}/edit`;
  const previewUrl = new URL(page.previewUrl, window.location.origin);
  previewUrl.searchParams.set("embed", "1");
  const [data, setData] = useState<Fields>();
  const [changes, setChanges] = useState<Record<number, string>>({});
  const [images, setImages] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(url, { signal: controller.signal }).then(response => response.json()).then(result => {
      if (result.ok) setData(result);
      else setError(result.error);
    }).catch(() => {
      if (!controller.signal.aborted) setError("无法读取页面");
    });
    return () => controller.abort();
  }, [url]);

  async function save() {
    if (!data || saving) return;
    setSaving(true);
    setError("");
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision: data.revision, changes, images }),
      });
      const result = await response.json();
      if (result.ok) saved(result.pageId);
      else setError(result.error);
    } catch {
      setError("保存状态未知，请刷新汇报编排后查看");
    } finally {
      setSaving(false);
    }
  }

  return <main className="page-edit-panel page-edit-standalone">
      <header><div><h1>编辑单页</h1><p>{page.title}</p></div>
        <a className="secondary" href={`?arrange=${encodeURIComponent(reportId)}`}>返回汇报编排</a></header>
      <div className="page-edit-workspace">
        <div className="page-edit-preview">
          <iframe title={`原页预览 · ${page.title}`} src={previewUrl.href} />
        </div>
        <div className="page-edit-controls">
          {error && <p className="error-text" role="alert">{error}</p>}
          {!data && !error && <p role="status">正在读取当前页…</p>}
          {data && data.fields.length === 0 && data.images.length === 0 && <p>未找到可直接编辑的文字。图片内文字和运行时生成的内容需要修改源稿。</p>}
          <div className="page-edit-fields">
            {data?.fields.map(({ id, text }, index) => <label key={id}>文字 {index + 1}
              <textarea value={changes[id] ?? text} maxLength={Math.max(4000, text.length)} disabled={saving}
                onChange={event => {
                  const value = event.target.value;
                  setChanges(current => {
                    const next = { ...current };
                    if (text === value) delete next[id];
                    else next[id] = value;
                    return next;
                  });
                }}/>
            </label>)}
            {data?.images.map(({id, name}, index) => <label key={`image-${id}`}>替换图片 {index + 1} · {name}
              <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" disabled={saving}
                onChange={event => {
                  const file = event.target.files?.[0];
                  setImages(current => {
                    const next = {...current};
                    delete next[id];
                    return next;
                  });
                  if (!file) return;
                  if (file.size > 2_000_000) { setError("单张图片需小于 2 MB"); return; }
                  const reader = new FileReader();
                  reader.onload = () => setImages(current => ({...current, [id]: String(reader.result)}));
                  reader.onerror = () => setError("图片读取失败");
                  reader.readAsDataURL(file);
                }} />
            </label>)}
          </div>
        </div>
      </div>
      <footer className="modal-actions"><button className="primary" disabled={saving || !(Object.keys(changes).length || Object.keys(images).length)}
        onClick={() => void save()}>{saving ? "正在保存…" : "保存并替换当前页"}</button></footer>
  </main>;
}

export function ReportPageEditorRoute({ reportId, pageId }: { reportId: string; pageId: string }) {
  const [selectedId, setSelectedId] = useState(pageId);
  const [page, setPage] = useState<Page>();
  const [status, setStatus] = useState("正在读取页面…");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let current = true;
    setPage(undefined);
    setStatus("正在读取页面…");
    void api.reportArrangement(reportId).then(result => {
      if (!current) return;
      if (result.ok === false) { setStatus(result.error || "无法读取汇报"); return; }
      const target = result.pages.find(item => item.id === selectedId);
      if (target) setPage(target);
      else setStatus("该页面已被替换或移出，请返回编排重新选择。");
    }).catch(() => { if (current) setStatus("无法连接 MineM"); });
    return () => { current = false; };
  }, [reportId, selectedId]);

  if (!page) return <main className="page-edit-standalone"><p role="status">{status}</p>
    <a href={`?arrange=${encodeURIComponent(reportId)}`}>返回汇报编排</a></main>;

  return <>
    {saved && <div className="page-edit-saved" role="status">页面已保存</div>}
    <ReportPageEditor key={page.id} reportId={reportId} page={page} saved={id => {
      window.history.replaceState(null, "", "?" + new URLSearchParams({ editReport: reportId, editPage: id }));
      setSelectedId(id);
      setSaved(true);
    }} />
  </>;
}
