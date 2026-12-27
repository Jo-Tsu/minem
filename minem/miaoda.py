"""Local Miaoda publishing. Only promote a rehearsed, immutable export."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

SKILL = Path.home() / ".codex/skills/feishu-deck-h5"
LOCK = threading.RLock()
JOBS = {}


def fingerprint(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("发布包包含符号链接")
        if path.is_file():
            with path.open("rb") as stream:
                content = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    content.update(chunk)
                digest.update(json.dumps([str(path.relative_to(root)), content.hexdigest()]).encode())
    return digest.hexdigest()


def run(root, slug, job, dry):
    python = os.environ.get("MINEM_PUBLISH_PYTHON") or sys.executable
    env = dict(os.environ, PATH=f"{Path(python).parent}:{Path.home()}/.local/bin:{os.environ.get('PATH','')}")
    if not (SKILL / "subskills/miaoda-publisher/publish.py").is_file():
        raise ValueError("请在运行 MineM 的本机安装飞书 Deck 发布技能")
    commands = [["bash", "assets/preflight.sh", "--profile", "miaoda-publish"],
                [python, str(Path(__file__).with_name("miaoda_adapter.py").resolve()), "--transport", "git", "--html", str(job["entry"]),
                 "--app-name=" + job["title"].encode()[:64].decode(errors="ignore"),
                 "--title=" + job["title"], "--slug", slug, "--catalog-root", str(root),
                 "--catalog-mode", "defer", "--scope", job["scope"]]]
    if job["scope"] == "public":
        commands[-1].append("--require-login")
    if dry:
        commands[-1].append("--dry-run")
    else:
        commands[-1].extend(["--operation-id", job["taskId"]])
    for cmd in commands:
        result = subprocess.run(cmd, cwd=SKILL, env=env, capture_output=True, text=True, timeout=1800)
        if result.returncode:
            detail = (result.stderr or result.stdout).lower()
            for key, message in [("modern_html", "平台返回 modern_html，已停止，请核对应用类型"),
                                 ("lark-cli not found", "请安装 lark-cli"),
                                 ("auth", "飞书身份失效，请重新授权 lark-cli"),
                                 ("token", "请检查飞书用户登录状态"),
                                 ("portable", "资源检查失败，请补齐离线资源"),
                                 ("resume", "上次发布尚未结束，请核对妙搭发布记录后恢复")]:
                if key in detail:
                    raise ValueError(message)
            raise ValueError("妙搭预检失败，请检查 Git、Python 和 lark-cli" if cmd == commands[0]
                             else "发布器执行失败，请检查应用权限和发布记录")
    receipt = json.loads(result.stdout)
    if receipt.get("dry_run") is not dry or receipt.get("slug") != slug:
        raise ValueError("发布回执不匹配，请核对平台记录")
    if not dry:
        url = urlsplit(receipt["deck_url"])
        if receipt.get("operation_id") != job["taskId"] or url.scheme != "https" or not url.hostname or url.hostname.endswith(".invalid") or not receipt.get("deck_release_id"):
            raise ValueError("发布回执不完整，请核对平台记录")
    return receipt


def request(root, report_id, payload, prepare):
    slug = "minem-" + hashlib.sha256(report_id.encode()).hexdigest()[:24]
    receipt = root / "decks" / slug / "publish-manifest.json"
    record = root / "tasks" / (slug + ".json")

    def save():
        record.parent.mkdir(parents=True, exist_ok=True)
        tmp = record.with_suffix(".tmp")
        tmp.write_text(json.dumps({k:v for k,v in job.items() if k not in ("entry","digest","token")}))
        tmp.replace(record)

    with LOCK:
        job = JOBS.get(slug)
        if not job:
            job = json.loads(record.read_text()) if record.exists() else {"phase": "idle"}
            if job["phase"] in ("busy", "ready"):
                job.update(phase="failed", message="服务已重启，请核对妙搭发布记录后再试")
                if receipt.is_file():
                    saved = json.loads(receipt.read_text())
                    if (saved.get("operation_id") == job.get("taskId") and saved.get("dry_run") is False
                            and saved.get("deck_release_id") and str(saved.get("deck_url")).startswith("https://")):
                        job.update(phase="done", message="发布成功，待页面验收")
                save()
            JOBS[slug] = job
        action = payload.get("action")
        if action == "status":
            data = {k: v for k, v in job.items() if k not in ("entry", "digest")}
            if receipt.is_file():
                try:
                    saved = json.loads(receipt.read_text())
                    if saved.get("dry_run") is False and str(saved["deck_url"]).startswith("https://"):
                        data.update(url=saved["deck_url"], published=saved["published_at"], app=saved["deck_app_id"])
                except (KeyError, ValueError, OSError):
                    pass
            if job.get("stage") == "upload" and job["phase"] == "busy":
                operation = receipt.parent / "operations" / (job["taskId"] + ".json")
                try:
                    stage = json.loads(operation.read_text()).get("stage")
                    if stage in ("DECK_RELEASE_CREATED", "DECK_RELEASE_CREATE_INTENT", "DECK_PUBLISHED"):
                        data.update(stage="release", message="等待妙搭完成部署并返回发布链接")
                except (OSError, ValueError):
                    pass
            return dict(ok=True, **data)
        if job["phase"] == "busy":
            raise ValueError("当前汇报正在处理")
        dry = action == "prepare"
        auto = action == "start"
        if dry or auto:
            scope = payload.get("scope")
            if scope not in ("keep", "tenant", "public"):
                raise ValueError("请选择访问范围")
            job = {"scope": scope, "token": secrets.token_hex(16)}
        elif action != "publish" or job["phase"] != "ready" or payload.get("token") != job["token"]:
            raise ValueError("检查记录已失效，请重新检查")
        job.update(phase="busy", taskId=secrets.token_hex(16), started=int(time.time()*1000),
                   stage="pack" if dry or auto else "confirm",
                   message="正在打包已确认页面" if dry or auto else "请在 Mac 系统窗口确认发布")
        save()
        JOBS[slug] = job

    def worker():
        try:
            if dry or auto:
                entry, title, count = prepare()
                with LOCK:
                    job.update(stage="check", entry=entry, title=title, count=count, message="正在模拟发布，检查资源和应用配置")
                digest = fingerprint(entry.parent)
                with LOCK:
                    job["digest"] = digest
                run(root, slug, job, True)
            if not dry:
                with LOCK:
                    job.update(stage="confirm", message="检查通过，请在 Mac 系统窗口确认发布")
                    save()
                # Imported HTML shares the browser origin. Require a trusted host gesture.
                if sys.platform != "darwin":
                    raise ValueError("正式发布需要在 Mac 本机启动 MineM")
                scope_label = {"keep":"保持权限", "tenant":"组织内", "public":"公开（需登录）"}[job["scope"]]
                script = ('on run argv\n display dialog (item 1 of argv) buttons {"取消","确认发布"} '
                          'default button "取消" cancel button "取消" with title "MineM · 妙搭"\nend run')
                prompt = f"发布至妙搭 · {scope_label} · {job['count']} 页\n{job['title'][:120]}\n{slug}"
                if subprocess.run(["/usr/bin/osascript", "-e", script, "--", prompt], timeout=120).returncode:
                    raise ValueError("未确认发布，未上传")
            if not dry and fingerprint(job["entry"].parent) != job["digest"]:
                raise ValueError("文件已改变，请重新检查")
            if not dry:
                with LOCK:
                    job.update(stage="upload", message="正在连接妙搭并上传汇报资源")
                    save()
                run(root, slug, job, False)
            with LOCK:
                job.update(phase="ready" if dry else "done", message="检查通过" if dry else "发布成功，待页面验收")
                save()
        except Exception as exc:
            with LOCK:
                job.update(phase="failed", message=str(exc) if type(exc) is ValueError else "任务中断，请先核对妙搭应用及发布记录")
                save()
    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "phase": "busy", "taskId": job["taskId"]}
