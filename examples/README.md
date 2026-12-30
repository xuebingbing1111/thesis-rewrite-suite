# 示例：一份合成论文的改写前后

这里的文字全部为合成演示内容，不来自任何真实论文。`demo-before.md` 刻意写入了模板连接词、AI 高频短语，并与 `demo-reference.txt` 有一段连续重合；`demo-after.md` 展示了在保留数字、术语和引用标记前提下的改写结果。

在仓库根目录运行：

```bash
# 改写前：AIGC 腔调基线诊断
python scripts/aigc_estimate.py --input examples/demo-before.md --segments

# 改写前：与参照片段的重合自查
python scripts/duplication_check.py --input examples/demo-before.md --ref examples/demo-reference.txt

# 改写前后：一致性硬门槛校验
python scripts/consistency_check.py --orig examples/demo-before.md --rewritten examples/demo-after.md --auto-terms

# 改写前后：引用对应关系检查
python scripts/citation_check.py --orig examples/demo-before.md --rewritten examples/demo-after.md

# 改写后：诊断复评
python scripts/aigc_estimate.py --input examples/demo-after.md
```

预期观察：

- 改写前的 AIGC 预估分数明显高于改写后，逐段标注能定位到具体段落和具体模板词；
- 与参照片段存在连续重合片段，改写后重合消失；
- 数字（`57444`、`51200`、`0.9123`、`91.23%`）与引用标记 `[1]` 在改写前后保持一致；
- `examples/demo-before.md` 的 `[Pn]` 编号与 `extract_docx_text.py` 从 docx 提取出的编号规则一致，可直接用于回写。

> 分数仅用于演示“定位问题”的用法，不代表任何官方检测系统的结果。