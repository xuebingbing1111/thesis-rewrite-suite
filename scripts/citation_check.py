#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""引用编号与参考文献基本规范自查（thesis-rewrite-suite）。

定位：在改写前后检查"正文引用标记 ↔ 文末参考文献"是否对应，并对参考文献
条目做基础格式提示。它是启发式自查，不是完整的 GB/T 7714 校验器；作者-年份
引用、上标引用、直接引语页码和具体著录格式仍需人工核对。

检查项：
  1. 识别"参考文献 / References"章节，提取 [n] 条目编号
  2. 检查参考文献编号是否重复、缺号、条目过短
  3. 检查条目是否包含出版年份、文献类型标识（如 [J]/[M]/[D]/[EB/OL]）
  4. 展开正文 [n]、[n,m]、[n-m] 引用标记，检查是否有引用无条目、条目未被引用
  5. 提示作者-年份式引用，交由人工复核

用法：
  python citation_check.py --input 全文.md
  python citation_check.py --orig 全文.md --rewritten 改写稿.md --json cite_report.json

纯标准库实现，无第三方依赖。
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

CITE_RE = re.compile(r"\[(\d+(?:\s*[-,，–—]\s*\d+)*)\]")
REF_ENTRY_RE = re.compile(r"^\s*[\[［](\d+)[\]］]\s*(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s*(.*)$")
REF_HEAD_RE = re.compile(r"^\s*(?:[#*\-]+\s*)?(?:参考文献|references|bibliography)\s*$", re.I)
TYPE_MARK_RE = re.compile(r"\[(?:J|M|D|C|N|R|S|P|G|Z|DB|CP|EB)(?:/OL)?\]", re.I)
YEAR_RE = re.compile(r"(?:19|20)\d{2}")
AUTHOR_YEAR_RE = re.compile(
    r"(?:[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z.\-\s]{0,24})"
    r"[（(]((?:19|20)\d{2})[a-z]?[）)]"
)


def load(path):
    return unicodedata.normalize("NFKC", Path(path).read_text(encoding="utf-8"))


def strip_para_mark(line):
    """去掉提取时加在标题/段落前的 [Pn] 编号。"""
    return re.sub(r"^\s*\[P\d+\]\s*", "", line)


def split_reference_section(text):
    """返回 (正文行, 参考文献行, 是否找到参考文献标题)。"""
    lines = text.splitlines()
    start = None
    ref_level = 7
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        heading_text = strip_para_mark(m.group(2).strip() if m else line.strip())
        if REF_HEAD_RE.match(heading_text) or REF_HEAD_RE.match(strip_para_mark(line)):
            start = i + 1
            ref_level = len(m.group(1)) if m else 1
            break
    if start is not None:
        ref_lines = []
        for line in lines[start:]:
            m = HEADING_RE.match(line)
            if m and len(m.group(1)) <= ref_level:
                break
            ref_lines.append(strip_para_mark(line))
        return lines[:start - 1], ref_lines, True

    # 没有标题时，退化为查找文末连续出现的 [n] 条目行
    ref_lines = []
    for line in lines:
        clean_line = strip_para_mark(line)
        if REF_ENTRY_RE.match(clean_line):
            ref_lines.append(clean_line)
    if len(ref_lines) >= 2:
        return lines, ref_lines, False
    return lines, [], False


def expand_citation_token(token):
    nums = []
    for part in re.split(r"\s*[，,]\s*", token):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < a <= b and b - a <= 200:
                nums.extend(range(a, b + 1))
        elif part.isdigit():
            nums.append(int(part))
    return nums


def analyze(text):
    body_lines, ref_lines, has_heading = split_reference_section(text)
    body = "\n".join(body_lines)
    problems, warnings = [], []

    ref_entries = {}
    duplicate_refs = []
    for line in ref_lines:
        m = REF_ENTRY_RE.match(strip_para_mark(line))
        if not m:
            continue
        num = int(m.group(1))
        content = m.group(2).strip()
        if num in ref_entries:
            duplicate_refs.append(num)
        ref_entries[num] = content

    ref_nums = set(ref_entries)
    if not ref_entries:
        warnings.append("未识别到参考文献条目（[1]/[2]…），无法核对正文引用与文末列表")
    if duplicate_refs:
        problems.append(f"参考文献编号重复: {sorted(set(duplicate_refs))}")
    if ref_nums:
        max_num = max(ref_nums)
        missing_nums = [n for n in range(1, max_num + 1) if n not in ref_nums]
        if missing_nums:
            problems.append(f"参考文献编号不连续，缺少: {missing_nums}")

    ref_format_issues = []
    for num in sorted(ref_entries):
        content = ref_entries[num]
        if len(content) < 8:
            ref_format_issues.append((num, "条目过短，疑似信息不完整"))
        if not YEAR_RE.search(content):
            ref_format_issues.append((num, "未找到出版年份"))
        if not TYPE_MARK_RE.search(content):
            ref_format_issues.append((num, "未找到文献类型标识（如 [J]/[M]/[D]/[EB/OL]）"))
    if ref_format_issues:
        shown = "；".join(f"[{n}] {msg}" for n, msg in ref_format_issues[:12])
        more = " 等" if len(ref_format_issues) > 12 else ""
        warnings.append(f"参考文献条目基础格式提示（需按学校规范人工核对）: {shown}{more}")

    cite_counts = Counter()
    cite_instances = 0
    for m in CITE_RE.finditer(body):
        nums = expand_citation_token(m.group(1))
        if nums:
            cite_instances += 1
            cite_counts.update(nums)
    cited_nums = set(cite_counts)

    if ref_nums and cited_nums:
        missing_refs = sorted(cited_nums - ref_nums)
        if missing_refs:
            problems.append(f"正文引用了不存在的参考文献编号: {missing_refs}")
        uncited = sorted(ref_nums - cited_nums)
        if uncited:
            warnings.append(f"参考文献未被正文引用（确认是否多余）: {uncited}")
    elif ref_nums and not cited_nums:
        warnings.append("文末有参考文献，但正文未发现 [n] 引用标记（可能是作者-年份式或漏标）")
    elif cited_nums and not ref_nums:
        warnings.append("正文有 [n] 引用标记，但未识别到参考文献列表")

    author_year_hits = sorted(set(m.group(0) for m in AUTHOR_YEAR_RE.finditer(body)))
    if author_year_hits:
        warnings.append(
            f"检测到 {len(author_year_hits)} 处作者-年份式引用，脚本只做提示，"
            f"请人工核对文末列表与格式（示例: {author_year_hits[:3]}）"
        )

    return {
        "ok": not problems,
        "problems": problems,
        "warnings": warnings,
        "reference_count": len(ref_entries),
        "reference_heading_found": has_heading,
        "citation_instances": cite_instances,
        "cited_unique": len(cited_nums),
        "missing_refs": sorted(cited_nums - ref_nums) if ref_nums else [],
        "uncited_refs": sorted(ref_nums - cited_nums) if ref_nums else [],
        "author_year_count": len(author_year_hits),
        "reference_format_issues": [
            {"ref": n, "issue": msg} for n, msg in ref_format_issues
        ],
        "cite_counts": {str(k): v for k, v in sorted(cite_counts.items())},
    }


def print_report(title, res):
    print("=" * 58)
    print(f" {title}")
    print("=" * 58)
    print(f" 参考文献条目: {res['reference_count']} 条"
          + ("" if res["reference_heading_found"] else "（未识别到标题，按条目行汇总）"))
    print(f" 正文引用标记: {res['citation_instances']} 处 / 涉及 {res['cited_unique']} 个编号")
    print("-" * 58)
    for p in res["problems"]:
        print(f" ❌ {p}")
    for w in res["warnings"]:
        print(f" ⚠️  {w}")
    if res["ok"] and not res["warnings"]:
        print(" ✅ 引用编号与参考文献对应关系通过")
    print("-" * 58)
    print(" 说明：本脚本只检查编号对应与基础格式，不是完整 GB/T 7714 校验器；")
    print("       作者-年份引用、上标引用、直接引语页码和具体著录格式请人工核对。")


def main():
    ap = argparse.ArgumentParser(description="引用编号与参考文献基本规范自查")
    ap.add_argument("--input", help="单篇论文 md/txt（改写前后均可）")
    ap.add_argument("--orig", help="原文 md/txt（与 --rewritten 成对使用）")
    ap.add_argument("--rewritten", help="改写稿 md/txt（与 --orig 成对使用）")
    ap.add_argument("--json", help="结果写入 JSON")
    args = ap.parse_args()

    if args.input:
        targets = [("引用规范自查报告", args.input)]
    elif args.orig and args.rewritten:
        targets = [("原文引用规范自查", args.orig), ("改写稿引用规范自查", args.rewritten)]
    else:
        ap.error("请使用 --input，或同时提供 --orig 与 --rewritten")

    results = {}
    all_ok = True
    for title, path in targets:
        res = analyze(load(path))
        results[path] = res
        print_report(title, res)
        if not res["ok"]:
            all_ok = False
        if args.json and len(targets) > 1:
            pass

    if args.json:
        payload = results if len(results) > 1 else next(iter(results.values()))
        Path(args.json).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"JSON 已写入: {args.json}")
    sys.exit(0 if all_ok else 2)


if __name__ == "__main__":
    main()