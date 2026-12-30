#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 Word 文档提取全文（thesis-rewrite-suite 整篇改写流程的入口）。

将 .docx 论文转为带段落编号的 Markdown，供 aigc_estimate.py /
duplication_check.py / consistency_check.py 消费。

- 保留段落顺序与层级线索（标题加 # 前缀，依据样式名 Heading/标题）
- 跳过图片占位与空段
- 表格转为 [TABLE-n] 占位标记（表格内容不参与改写，改写后由 writeback_docx.py 原样保留）
- 输出段落编号索引，供 writeback_docx.py 回写时按编号对位

用法：
  python extract_docx_text.py --input 毕业论文.docx --output 论文全文.md
  python extract_docx_text.py --input 毕业论文.docx --output 论文全文.md --json 段落索引.json

依赖：python-docx（pip install python-docx）
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    from docx import Document
except ImportError:
    print("缺少 python-docx：请先执行 pip install python-docx")
    sys.exit(1)


def para_level(style_name):
    s = (style_name or "").lower()
    if "heading 1" in s or s in ("标题 1", "标题1"):
        return 1
    if "heading 2" in s or s in ("标题 2", "标题2"):
        return 2
    if "heading 3" in s or s in ("标题 3", "标题3"):
        return 3
    if "heading" in s or s.startswith("标题"):
        return 4
    return 0


def is_body_text(p):
    """过滤：空段、纯图片段（无文字）、页眉类短噪声。"""
    return bool(p.text.strip())


def main():
    ap = argparse.ArgumentParser(description="docx 全文提取（带段落编号）")
    ap.add_argument("--input", required=True, help="论文 .docx 文件")
    ap.add_argument("--output", required=True, help="输出 Markdown 文件")
    ap.add_argument("--json", help="输出段落索引 JSON（供回写对照）")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"错误：找不到输入文件 {args.input}")
        sys.exit(1)
    if src.suffix.lower() not in (".docx", ".docm"):
        print(f"错误：{src.name} 不是 .docx 文件（.doc 老格式请先用 Word 另存为 .docx）")
        sys.exit(1)
    try:
        doc = Document(str(src))
    except Exception as e:
        print(f"错误：无法打开 {src.name}（{e}）。请确认文件为有效的 docx 且未被占用。")
        sys.exit(1)
    records = []       # 段落索引：编号、类型、文本
    md_lines = []
    body_no = 0

    for block in iter_block_items(doc):
        if block["kind"] == "table":
            body_no += 1
            rows = block["obj"].rows
            cols = len(rows[0].cells) if rows else 0
            md_lines.append(f"[TABLE-{body_no}] {len(rows)}行×{cols}列（表格内容不参与改写）")
            md_lines.append("")
            records.append({"no": body_no, "type": "table", "style": "table",
                            "text": f"[表格，{len(rows)}行]", "skip": True})
            continue
        p = block["obj"]
        text = p.text.strip()
        if not is_body_text(p):
            continue
        body_no += 1
        lvl = para_level(p.style.name)
        rec = {"no": body_no, "type": "heading" if lvl else "para",
               "style": p.style.name, "text": text, "skip": False}
        records.append(rec)
        if lvl:
            md_lines.append("#" * min(lvl, 6) + f" [P{body_no}] {text}")
        else:
            md_lines.append(f"[P{body_no}] {text}")
        md_lines.append("")

    if body_no == 0:
        print("错误：文档中没有提取到任何文本内容（可能为空文档或纯扫描图片）。")
        sys.exit(1)
    Path(args.output).write_text("\n".join(md_lines), encoding="utf-8")
    print(f"OK -> {args.output}")
    print(f"共 {body_no} 个内容块（正文段 + 标题 + 表格占位）")

    if args.json:
        Path(args.json).write_text(json.dumps(records, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        print(f"段落索引 -> {args.json}")


def iter_block_items(doc):
    """按文档顺序迭代段落与表格（body 级，标准实现）。"""
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield {"kind": "paragraph", "obj": Paragraph(child, doc)}
        elif child.tag == qn("w:tbl"):
            yield {"kind": "table", "obj": Table(child, doc)}


if __name__ == "__main__":
    main()
