# 参与贡献

感谢你愿意改进 Thesis Rewrite Suite。无论是报告脚本 bug、补充不同学科的误报/漏报案例，还是改进策略手册，都很有价值。

## 基本原则

以下边界不接受妥协，相关 PR 不会被合并：

- **学术诚信优先**：本技能只优化用户本人真实研究产出的表达，不提供把他人成果“洗”成原创的能力，也不承诺过检。
- **本地优先、不联网**：所有脚本必须在本地完成，不引入上传论文、调用外部检测接口或收集用户数据的代码。
- **不虚构内容**：改写策略不得引导新增原文没有的实验、数据、指标、文献或接口。
- **分数只是诊断**：不要为了提高某个启发式分数而牺牲语义保真、术语一致性或引用准确。
- **向后兼容**：尽量保持现有 CLI 参数与输出字段不变；确需变更时在 PR 中说明迁移方式。

## 开发环境

```bash
git clone https://github.com/xuebingbing1111/thesis-rewrite-suite.git
cd thesis-rewrite-suite
pip install python-docx
python -m unittest discover -s tests -v
```

- 运行环境：Python 3.9+。
- 除 `extract_docx_text.py`、`writeback_docx.py` 依赖 `python-docx` 外，其余脚本只使用标准库。
- 不要提交真实论文、个人身份信息或学校内部资料；测试与示例请使用合成文本（参考 `examples/`）。

## 提交 Issue

请尽量包含：

1. 运行的脚本与完整命令；
2. 输入类型（docx / md / txt）、大致篇幅，以及一份**脱敏后的最小复现样例**；
3. 期望结果与实际结果（可贴终端输出）；
4. 操作系统、Python 版本、是否安装 `python-docx`。

## 提交 Pull Request

- 一个 PR 聚焦一件事，说明“为什么要改”和“改了什么”。
- 涉及脚本行为变化时，请补充或更新 `tests/test_smoke.py`。
- 更新面向用户的文档（`README.md` / `SKILL.md` / `references/strategies.md`），并在 `CHANGELOG.md` 的 `Unreleased` 下添加条目。
- 确保本地测试全部通过：

```bash
python -m unittest discover -s tests -v
```

## 代码风格

- 脚本保持单文件可独立运行，沿用现有的 `argparse` 命令行接口与中文报告风格。
- 新增规则时优先解释“这是定位问题的诊断信号”，避免写成“必须达到的指标”。
- 不要引入重型依赖；确有必要时请先在 Issue 中讨论。