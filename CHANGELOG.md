# Changelog

本项目的所有重要变更都会记录在此文件。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [1.0.0] - 2026-12-30

首次公开发布。

### Added

- `SKILL.md`：整篇论文改写 7 步流水线（备份 → 提取 → 改写档案 → 论证与引用梳理 → 分章精修 → 全文校验 → 回写 docx）与局部快速模式。
- 内置学术诚信预检：仅优化本人真实研究产出，引用内容不参与改写，不虚构数据与文献，不承诺过检。
- 6 个脚本：
  - `scripts/extract_docx_text.py`：docx 提取为带 `[Pn]` 段落编号的 Markdown，并输出段落索引 JSON；
  - `scripts/aigc_estimate.py`：7 维 AIGC 腔调本地启发式预估，支持整篇 / 单段 / 逐段分数与 JSON 输出；
  - `scripts/duplication_check.py`：内部重复与本地参照文本连续重合片段自查；
  - `scripts/consistency_check.py`：改写前后数字、引用标记、术语一致性硬门槛校验；
  - `scripts/citation_check.py`：正文 `[n]` 引用与文末参考文献对应及基础格式检查；
  - `scripts/writeback_docx.py`：改写稿按 `[Pn]` 回写原 docx，保留段落样式与引用上标，自动备份并跳过混合格式 / 图片 / 公式段落。
- `references/strategies.md`：P0/P1/P2 分层改写策略、论证结构梳理清单、引用规范检查清单、禁改清单与指标说明。
- `examples/`：合成演示论文改写前后对照与参照片段，用于演示诊断与校验流程。
- `tests/test_smoke.py`：覆盖提取、诊断、重复自查、引用检查、一致性校验、回写与自动备份的端到端冒烟测试。
- GitHub Actions CI：在 Ubuntu / Windows 与多个 Python 版本上运行测试。

### Documentation

- 参考 [garrytan/gstack](https://github.com/garrytan/gstack) 的开源 README 写法重写项目说明：一眼看懂它做什么、怎么开始、三件事先做、一次完整改写经历什么、已知限制与隐私说明。
- 补充 `CONTRIBUTING.md`、`CHANGELOG.md`、`.gitignore`、`.gitattributes`、`requirements.txt` 与 Issue 模板。

[Unreleased]: https://github.com/xuebingbing1111/thesis-rewrite-suite/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/xuebingbing1111/thesis-rewrite-suite/releases/tag/v1.0.0