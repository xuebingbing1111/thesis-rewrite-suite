# Thesis Rewrite Suite（论文降重与 AIGC 表达优化技能）

[![CI](https://github.com/xuebingbing1111/thesis-rewrite-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/xuebingbing1111/thesis-rewrite-suite/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![Agent Skill](https://img.shields.io/badge/Agent-Skill-7c3aed.svg)](#安装)

**一个给论文写作者的 Agent 技能：把整篇论文交给它，用规范的学术修改减少模板化表达、无意义重复和引用问题，再把改好的内容写回原来的 Word 文档。**

它面向正在写毕业论文、课程论文和期刊投稿的学生与研究者，在 Claude Code、Codex CLI 或其他支持 `SKILL.md` 的 Agent 里使用。免费，MIT 开源。

> **先说清楚边界**：它只优化**你本人真实研究产出**的表达，不把别人的文字“洗”成原创，不虚构数据、文献或实验；引用、数字、公式、表格不参与改写；本地分数只用来定位问题，不能预测知网 / 维普 / 朱雀等官方系统的结果，也**不承诺过检**。

## 它做什么

| 能力 | 说明 |
|---|---|
| 📖 **整篇通读与改写** | 直接喂整篇论文（docx / md / txt）：自动提取全文 → 构建改写档案（禁改清单 / 术语表 / 引用分布 / 段落功能矩阵）→ 论证与引用梳理 → 分章批量精修 → 全文校验 → 回写原 docx |
| 🧭 **三层改写策略** | P0 必做（场景化重写、自然承接、空话与无意义重复控制、高密度句拆解、条款结构保护）+ P1 建议（句长节奏、骨架重组、视角微调）+ P2 可选（成语适度、学术边界复核） |
| 🧠 **论证结构梳理** | 逐段检查“论点—证据—解释—限定”，把文献综述从逐篇流水账改成按主题 / 方法 / 争议组织，并让研究空白与本文贡献对齐 |
| 🔍 **引用规范检查** | 核对正文 `[n]` 与文末参考文献编号是否一一对应、有无缺号 / 重号 / 未被引用条目，并提示基础著录要素；具体 GB/T 7714 格式仍需人工确认 |
| ⛔ **禁改清单** | 专业术语、数字指标、公式、引用标记、参考文献条目、图表编号——任何策略不得触碰 |
| 🛡️ **诚信预检** | 开工前强制确认内容为本人真实研究产出；引用他人内容走规范引用而非改写；不虚构数据或文献 |
| 📊 **本地 AIGC 腔调预估** | 7 维启发式评分（模板连接词密度 / AI 高频短语 / 句长均匀度 / 排比密度 / 段长均匀度 / 缓冲词缺失 / 词汇多样性），0–100 分 + 逐段问题标注，用来定位问题 |
| 🔁 **重复表达自查** | 模拟“连续 13 字重合”口径，检测文本内部自我重复，以及与本地参照文本（旧稿 / 往届论文 / 文献原文）的重合片段 |
| ✅ **一致性校验** | 改写前后硬门槛：数字清单 diff、引用标记完整性、术语次数核对、术语漂移提示——校验不过不交付 |
| 📝 **docx 提取与回写** | 提取整篇 docx 为带段落编号的 Markdown；改写后按编号回写，保留段落样式与首 run 格式、保留 `[n]` 引用上标；混合格式 / 图片 / 公式段落自动跳过并列入人工复核清单 |

> 本地预估分数是**问题定位器**，不是必须压到某个数字的硬指标。不同学科文体差异很大，请不要为了降分把论文改坏。

## 开始使用

打开 Claude Code、Codex CLI 或其他支持 Skill 的 Agent，直接说：

```text
Install thesis-rewrite-suite from https://github.com/xuebingbing1111/thesis-rewrite-suite
```

安装后，把论文放进工作目录，对它说：

```text
用 thesis-rewrite-suite 帮我整篇降重并降低 AIGC 风险，改完回写 docx
```

Claude Code 里可以用 `/thesis-rewrite-suite`，Codex CLI 里用 `$thesis-rewrite-suite`；不同版本的调用语法可能略有差异，直接说“用 thesis-rewrite-suite 技能帮我……”同样可以。

### 手动安装

```bash
# Claude Code（bash）
git clone https://github.com/xuebingbing1111/thesis-rewrite-suite.git ~/.claude/skills/thesis-rewrite-suite

# Codex CLI（bash）
git clone https://github.com/xuebingbing1111/thesis-rewrite-suite.git ~/.codex/skills/thesis-rewrite-suite
```

```powershell
# Claude Code（Windows PowerShell）
git clone https://github.com/xuebingbing1111/thesis-rewrite-suite.git "$HOME\.claude\skills\thesis-rewrite-suite"

# Codex CLI（Windows PowerShell）
git clone https://github.com/xuebingbing1111/thesis-rewrite-suite.git "$HOME\.codex\skills\thesis-rewrite-suite"
```

其他支持 `SKILL.md` 的 Agent（如 WorkBuddy 等），把整个仓库放进它的技能目录即可。

**环境要求**：Python 3.9+。`aigc_estimate.py`、`duplication_check.py`、`consistency_check.py`、`citation_check.py` 四个脚本**纯标准库零依赖**；`extract_docx_text.py` 和 `writeback_docx.py` 需要：

```bash
pip install python-docx
```

**安装验证**：重开 Agent 会话，对它说“帮我用规范改写降低这篇论文的查重和 AIGC 风险”——如果 Agent 读取了本仓库的 `SKILL.md` 并调用 `scripts/` 下的脚本，就说明安装成功。也可以手动运行：

```bash
python scripts/aigc_estimate.py --text "这里放一段超过一百字的待检测文本……"
```

## 三件事先做

不用一次学完所有功能，先挑一个最接近你当前处境的用法。

- **整篇精修并回写 Word**：论文初稿定了，想在交查重前系统改一遍。对 Agent 说“帮我整篇降重并优化这篇论文，用规范写法改，保留数据和引用”。它会走完整流水线，最后交付改写后的 docx、前后对照表、校验报告和人工复核清单。
- **只体检，不动刀**：不确定问题在哪，先让 Agent 跑一遍诊断——“先帮我做一次全文体检：AIGC 腔调、重复表达、引用规范，先别改”。你会拿到一份带逐段标注的报告，再决定改哪些段。
- **局部精修**：只想改摘要或某一两段。直接把段落发给它：“帮我改这段，保留引用和数据：……”。走快速路径，不启动整篇流水线。

## 一次整篇改写会经历什么

1. **备份**：先给原论文做一份带时间戳的副本，不满意可随时回滚。
2. **全文接入**：docx 用 `extract_docx_text.py` 提取为带 `[Pn]` 段落编号的 Markdown，并保留段落索引供回写；md / txt 直接使用。
3. **构建改写档案**：跑 AIGC 基线、内部重复、引用基线，通读全文后落成文字档案——逐段功能与问题、禁改清单（数字 / 引用 / 术语 / 公式图表）、论证主线、引用问题。
4. **论证与引用梳理**：动笔前先检查每段“论点—证据—解释—限定”是否完整、综述是否按主题组织、正文引用与文末列表是否对应。
5. **分章精修**：按批次改写，术语全文一致、改写前重读前后段、边写边存，并且**每个待回写段落都保留 `[Pn]` 标记**。
6. **全文校验**：`consistency_check.py` 卡数字 / 引用 / 术语，`citation_check.py` 查引用对应，再跑一遍诊断复评。硬门槛不通过就修复重跑，绝不带病交付。
7. **回写 docx**：`writeback_docx.py` 按 `[Pn]` 对位写回原文档，保留段落样式与引用上标；表格、图片、公式和混合格式段落跳过并列入人工复核清单。回写后在 Word 里全选按 **F9** 更新目录页码。

### 示例输出（节选）

仓库里的 [`examples/`](examples/) 有一份合成演示论文（非真实论文）。对它运行诊断，会看到类似下面的输出：

```text
========================================================
 AIGC 腔调本地预估报告（启发式，非官方检测结果）
========================================================
 总分: 85.8 / 100   等级: 高风险
--------------------------------------------------------
 逐段问题标注:
  [段2] 首先，随着大数据技术的快速发展，数据挖掘在诸多领域发挥着重要作用。其次，传统的分…
      - 模板连接词 3 次：首先、其次、综上所述
      - AI 高频短语 2 次：旨在、具有重要意义
--------------------------------------------------------
 本地启发式预估，与知网/维普/朱雀等官方系统不同源，仅供改写方向参考，以学校指定查重系统为准。
```

改写后再跑一致性校验：

```text
 数字项: 原文 9 种 / 改写稿 9 种
 引用标记: 原文 2 个 / 改写稿 2 个
 ✅ 全部通过：数字/引用/术语与原文一致
```

## 内置的 6 个脚本

| 脚本 | 作用 | 依赖 |
|---|---|---|
| `scripts/extract_docx_text.py` | docx 全文提取为带 `[Pn]` 编号的 Markdown，输出段落索引 JSON | `python-docx` |
| `scripts/aigc_estimate.py` | AIGC 腔调本地预估：整篇 / 单段 / 逐段分数，支持 `--json` | 标准库 |
| `scripts/duplication_check.py` | 内部重复 + 与本地参照文本的连续重合片段自查 | 标准库 |
| `scripts/consistency_check.py` | 改写前后数字 / 引用 / 术语一致性硬门槛校验 | 标准库 |
| `scripts/citation_check.py` | 正文引用编号与文末参考文献对应及基础格式检查 | 标准库 |
| `scripts/writeback_docx.py` | 改写稿按 `[Pn]` 回写原 docx，保留格式并自动备份 | `python-docx` |

常用命令（Windows PowerShell / CMD 直接整行复制；`<skill_dir>` 为本仓库根目录）：

```bash
# 1. 提取全文
python <skill_dir>/scripts/extract_docx_text.py --input 毕业论文.docx --output 全文.md --json 段落索引.json

# 2. 基线诊断
python <skill_dir>/scripts/aigc_estimate.py --input 全文.md --segments --json aigc_baseline.json
python <skill_dir>/scripts/duplication_check.py --input 全文.md
python <skill_dir>/scripts/citation_check.py --input 全文.md --json citation_baseline.json

# 3. Agent 按策略分章精修（见 SKILL.md 与 references/strategies.md）

# 4. 校验
python <skill_dir>/scripts/consistency_check.py --orig 全文.md --rewritten 改写稿.md --auto-terms
python <skill_dir>/scripts/citation_check.py --orig 全文.md --rewritten 改写稿.md --json citation_after.json

# 5. 回写原 docx（可加 --dry-run 先预览，不产生任何文件）
python <skill_dir>/scripts/writeback_docx.py --docx 毕业论文.docx --index 段落索引.json --rewritten 改写稿.md --output 改写后.docx
```

完整策略手册、论证结构清单、引用规范检查清单与禁改清单见 [`references/strategies.md`](references/strategies.md)。

## 已知限制（使用前必读）

- **不联网查重**：本地脚本没有互联网比对库，与知网 / 维普 / 朱雀等官方系统不同源，只能检测文本内部重复和与**本地参照文件**的重合，不能替代官方查重。
- **不承诺过检**：所有分数都是启发式诊断，未经多学科论文校准；是否修改取决于段落是否真有模板腔、空话或逻辑问题，不要为了分数机械改写。
- **docx 提取**：表格只保留 `[TABLE-n]` 占位（内容不提取）；页眉、页脚、脚注、尾注、文本框不提取；纯图片段落跳过；`.doc` 老格式不支持（请先用 Word 另存为 `.docx`）。
- **docx 回写**：保留段落样式与首 run 格式；段内混合格式（局部加粗、斜体、字号变化、颜色 / 高亮不一致）不会自动保留，这类段落会跳过并列入人工复核清单；上标引用 `[n]` 有专门保护路径；非引用上标（`m²`、`R²` 等）、文字位于超链接 / 域代码 / 批注等结构的段落也会跳过；表格、图片、公式一律不回写；改写稿必须为每个待回写段落保留 `[Pn]` 标记。
- **一致性校验**：数字识别不覆盖负号 / 科学计数法 / 中文数字 / 区间；引用只校验 `[n]` 标记完整性，结果请人工复核。
- **引用检查**：只做编号对应与基础格式提示，不是完整 GB/T 7714 校验器；作者-年份引用、上标引用、直接引语页码与具体著录格式需人工核对。
- **输入格式**：支持 `.docx`、`.md`、`.txt`；不直接处理 PDF，请先转换。

## 学术诚信边界（内置，不可关闭）

- 仅适用于优化**本人真实研究产出**的表达；用于把他人成果“洗”成原创属于学术不端，技能会识别并拒绝。
- 引用他人的观点 / 数据**不参与改写**；引用格式与对应关系只做检查，不替代规范引用。
- 改写不得新增虚构内容，不得改变数字、术语、因果方向与限定词强度。
- 本地预估与官方系统**不同源**，结果仅供改写方向参考，以学校指定查重系统为准；本技能不承诺任何“保证过检”。

## 隐私

所有脚本都在本地运行，不包含任何网络请求，不会上传你的论文。请不要把未发表的论文全文、个人身份信息或学校内部资料提交到 Issue / PR；反馈问题时请使用脱敏后的合成样例（可以参考 [`examples/`](examples/)）。

## 参与贡献

欢迎提 Issue 和 PR：报告脚本 bug、补充不同学科的误报 / 漏报案例、改进策略手册或增加测试样例。提交前请先阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，并确保本地测试通过：

```bash
pip install python-docx
python -m unittest discover -s tests -v
```

版本变化见 [`CHANGELOG.md`](CHANGELOG.md)。

## 致谢

策略框架受 [Stars-OC/thesis-creator](https://github.com/Stars-OC/thesis-creator)（MIT License）启发，本仓库全部代码为独立实现。

## 许可证

[MIT License](LICENSE) —— 可自由使用、修改、分发与商用，请保留版权声明。