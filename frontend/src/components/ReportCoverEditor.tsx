import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import type { ReportCover, ReportCoverCopy } from "../types";

export const emptyCoverCopy: ReportCoverCopy = {
  coverTitle: "", coverSubtitle: "", coverAuthor: "", coverDate: "", coverSmallPrint: "",
};

function coverFields(template: string): [keyof ReportCoverCopy, string, number][] {
  if (template === "interactive") {
    return [["coverTitle", "封面主标题", 48], ["coverSubtitle", "封面副标题", 80]];
  }
  const left = template === "cover-1";
  return [
    ["coverTitle", "封面主标题", left ? 24 : 48],
    ["coverSubtitle", "封面副标题", left ? 48 : 80],
    ["coverAuthor", "署名 / 团队", 48],
    ["coverDate", "封面日期", 24],
    ["coverSmallPrint", "封面小字", 96],
  ];
}

export function coverCopyValid(template: string, copy: ReportCoverCopy) {
  return Boolean(copy.coverTitle.trim()) && coverFields(template).every(([key, , limit]) => copy[key].trim().length <= limit);
}

export function CoverFields({ template, copy, change, busy }: {
  template: string;
  copy: ReportCoverCopy;
  change: (copy: ReportCoverCopy) => void;
  busy: boolean;
}) {
  return <>
    <p className="cover-layout-hint">{template === "interactive" ? "文字会沿用原封面的布局与动画。" : template === "cover-1" ? "左侧排版，署名、日期和小字位于标题下方。" : "居中排版，署名、日期和小字位于渐变主标题下方。"}</p>
    {coverFields(template).map(([key, label, limit]) => <label className="import-field" key={key}>
      <span>{label}</span>
      <input required={key === "coverTitle"} value={copy[key]} maxLength={limit} disabled={busy}
        placeholder={key === "coverTitle" ? undefined : "选填"}
        onChange={(event) => change({ ...copy, [key]: event.target.value })} />
      {copy[key].trim().length > limit && <small role="alert">此模板最多填写 {limit} 字。</small>}
    </label>)}
  </>;
}

export function ReportCoverEditor({ reportId, close, saved }: { reportId: string; close: () => void; saved: () => void }) {
  const [cover, setCover] = useState<ReportCover | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  useEffect(() => {
    let active = true;
    void api.reportCover(reportId).then((data) => {
      if (!active) return;
      if (data.ok === false) setError(data.error || "无法读取封面");
      else setCover(data.cover);
    });
    return () => { active = false; };
  }, [reportId]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!cover || saving.current || !coverCopyValid(cover.coverTemplateId, cover)) return;
    saving.current = true;
    setBusy(true);
    setError("");
    try {
      const data = await api.updateReportCover(reportId, cover);
      if (data.ok === false) setError(data.error || "封面保存失败");
      else saved();
    } finally {
      saving.current = false;
      setBusy(false);
    }
  };

  return <div className="modal import-modal" role="dialog" aria-modal="true" aria-labelledby="edit-report-cover-title">
    <button className="modal-mask" type="button" disabled={busy} onClick={close} aria-label="关闭" />
    <form className="import-panel report-create-panel" onSubmit={submit}>
      <header><h2 id="edit-report-cover-title">编辑封面</h2></header>
      {cover ? <CoverFields template={cover.coverTemplateId} copy={cover}
        change={(copy) => setCover({ ...copy, coverTemplateId: cover.coverTemplateId })} busy={busy} />
        : !error && <p role="status">正在读取封面…</p>}
      {error && <p role="alert">{error}</p>}
      <footer>
        <button className="primary" type="submit" disabled={busy || !cover || !coverCopyValid(cover.coverTemplateId, cover)}>保存封面</button>
        <button className="secondary" type="button" disabled={busy} onClick={close}>取消</button>
      </footer>
    </form>
  </div>;
}
