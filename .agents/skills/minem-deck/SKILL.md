---
name: minem-deck
description: 用户的默认 PPT、演示文稿、汇报、客户方案、工作坊幻灯片创作与修改流程。用飞书 Deck 技能设计、制作、移植、转换、验证交互式 HTML，使用 MineM 管理素材、编排、归档和交付。适用于未点名 MineM 的个人 PPT 制作请求。
---

# 个人汇报工作流

仅在制作或管理汇报时使用。以当前任务与明确格式要求为准。默认 PPT 为可播放 HTML 汇报，明确要求 .pptx 时另做可编辑 PowerPoint 并说明交互差异。只做分析、草稿或预览时不自动入库。

## 制作前
- 项目根目录为本文件所在目录向上三级。先读其 AGENTS.md、docs/MineM_EXPORT_STANDARD.md 和目标汇报规范。查实际播放器同类参考页和已确认编排。当前页明确要求优先，其次目标汇报规范，再用技能默认值。单份汇报的特殊要求仅适用于该汇报。
- 在项目根目录设 S="$PWD/.agents/skills"，D=$S/feishu-deck-h5，M=$S/minem-deck/scripts/minem。若项目缺少飞书技能，按 AGENTS.md 从 ~/.codex/skills/ 查找对应技能，并将 D 指向实际的 feishu-deck-h5 目录。M 是 MineM CLI 包装器，文件参数用绝对路径。先运行 "$M" --json status，按 asset、report pages 帮助定位素材、页 ID、隐藏状态和版本。服务不可用时保留本地待入库文件与记录，不能误写其他库。
- 加载 D/SKILL.md 原版总控和 references/workflow.yaml 对应模式。运行 python3 "$D/assets/skill-contract.py" route GENERATION 或对应模式。仅注册了 operation 的任务用 --compact --operation，例如 EDIT 的 edit-text、edit-insert、fragment-motion。按返回指引加载子技能、任务卡、检查与经验文档。不要执行其他宿主安装钩子、自动发布、读取无关会话或上传客户资料。
- 独立本地 runs/<项目>/ 保存 deck.json、素材、版本和页面映射。记录需求原文、稳定 slide key、MineM 页面 ID、内容哈希、参考页与验收条件。修改前留快照，页面号只用于定位，明确插入或替换，核对来源和目标。内容变化后更新映射和失效的审查记录。

## 创作与经验
- 新稿走 designer → renderer，读 references/design-first.md、layout-recipes.md。先确定听众、时长、叙事、大纲、主题、信息层级、留白及品牌。按原技能选择 raw、canvas 或模板，复用预合成品牌图。移植先读 IMPORT-RAW-DECK-LESSONS-2026-05-30.md。沿用原版校验与修复规则，保留内容和媒体，历史 HTML 无需强制转换。
- 交互先看同类页和 references/motion-system.md、task-cards/motion-*.md 对应卡。默认保留原生错落入场，按需求选分步揭示、点击放大、跨页 Magic Move、GSAP 或 simulator 独立原型。自定义页级动效写入 slide.custom_css，按 key 隔离，尊重减少动态效果。验证初态、点击路径、中间态、终态、回退重播、离页停音、键盘焦点和全屏。勿让原型抢占外层翻页。检查懒加载的非首页，尤其 ≥20 页或 ≥2 iframe。
- 现有稿走 editor 及 deck-cli，禁止只改渲染产物。PPTX 输入加载同级 pptx-to-deck/SKILL.md，用 bash "$S/pptx-to-deck/assets/run.sh" "$INPUT" "$OUT" --renderer "$D" 调用技能的 Python 3.12 环境（若使用全局安装，改用对应的 run.sh），核对近似还原项。PDF 加载同级 feishu-deck-pdf/SKILL.md，用项目 .venv/bin/python 调用其导出脚本，混编稿以 MineM 确认页序为准。
- 若 20261218 版 PPTX 转换器忽略白底，项目附带 `patches/pptx-white-background.patch`。在项目根目录用 `git apply --check .agents/skills/minem-deck/patches/pptx-white-background.patch` 核对项目内安装的版本，匹配时可用 `git apply` 应用该补丁。已修复的版本无需重复应用。

## 验收和入库
- 用项目 .venv/bin/python 运行 "$D/deck-json/render-deck.py" "$RUN/deck.json" "$RUN/output" --final --delivery-shape folder （RUN 为绝对 runs/<项目> 路径）。普通 linked 预览不可入库。静态、视觉、分布、交互、资源检查失败时修复源文件并重验，禁止关闭检查。逐页查看实际截图并记录版本、截图哈希和结论。
- 从通过验收的 output 单独暂存根 index.html 与完整相对依赖，排除审核页、日志和开发文件，按项目标准校验并打 ZIP。新稿查重后执行 "$M" --json import report "$ZIP" --wait，保存任务和汇报 ID。超时先查任务。改已有稿按 import page 与 report page add/replace 帮助仅更新目标页，保留其他页、隐藏状态与原版，不重复导入整稿。
- 用 report pages 和实际 MineM 播放器逐页复核，再按 report export 帮助导出完整 ZIP，核对清单、页序、媒体哈希、断网 file 播放及隔离再导入。报告本地源文件、MineM 链接、交付物和未通过项。禁止将未验证的结果标为已交付。
