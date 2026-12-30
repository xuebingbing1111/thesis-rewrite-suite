#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""重复表达与连续重合片段自查工具（thesis-rewrite-suite）。

模拟"连续 N 字重合"类查重规则（默认 13 字，知网口径常见值），本地自查：
  1. 主文本内部自我重复（跨章复述、无意义重复表述）
  2. 主文本 vs 参照文档（旧稿/往届论文/文献原文）
多参照文件时，重合率按主文位置去重（同一段同时命中多个参照只计一次）。
注意：用于定位不必要重复，不要求机械"清零"；术语、法条、专名等合理重合需人工保留。

纯标准库实现，无第三方依赖。自动剥离 [Pn]/[TABLE-n]/Markdown 标记后再统计。

用法：
  python duplication_check.py --input 论文.md --ref 往届论文.txt --ref 文献原文.txt
  python duplication_check.py --input 论文.md --ngram 13 --json out.json

声明：本地自查与知网/维普等官方系统不同源（无互联网比对库），只能检测"与本地
参照文本的重合"，不能替代官方查重；结果用于定位不必要重复，不追求机械清零。
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

DEFAULT_NGRAM = 13
MD_MARKS = re.compile(r"\[P\d+\]|\[TABLE-\d+\][^\n]*|^[ \t]*#+[ \t]*", re.M)


def strip_marks(text):
    """剥离段落编号/表格占位/Markdown 标题标记。"""
    return MD_MARKS.sub("", text)


def normalize(text):
    """规范化：全角转半角、去所有空白，保留标点与文字（查重口径近似）。"""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", "", text)


def clean(text):
    return normalize(strip_marks(text))


def ngram_set(norm, ngram):
    """参照文本的 n-gram 存在性集合。"""
    return {norm[i:i + ngram] for i in range(len(norm) - ngram + 1)}


def merge_spans(spans, min_len):
    """合并重叠/相邻区间，过滤小于 min_len 的片段。"""
    merged = []
    for s, e in sorted(spans):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged if e - s >= min_len]


def find_matches(norm_main, ref_grams, ngram, min_len):
    """主文本中所有命中参照 n-gram 的位置，合并为最长连续重合区间。

    连续 k 个相邻 n-gram 命中会合并为一条长 span（这正是我们要的效果），
    因此无需贪心回溯扩展。
    """
    hits = []
    for i in range(len(norm_main) - ngram + 1):
        if norm_main[i:i + ngram] in ref_grams:
            hits.append((i, i + ngram))
    return merge_spans(hits, min_len)


def find_self_repeats(norm_main, ngram, min_len):
    """主文本内部自我重复：合并重叠位置后报告重复区域（而非逐 gram 报告）。"""
    pos_map = {}
    for i in range(len(norm_main) - ngram + 1):
        pos_map.setdefault(norm_main[i:i + ngram], []).append(i)
    spans = []
    for gram, positions in pos_map.items():
        if len(positions) >= 2:
            spans.append((positions[0], positions[0] + ngram))
    merged = merge_spans(spans, min_len)
    out = []
    for s, e in merged:
        # 统计该重复区域覆盖到的出现次数（取区域内任一 gram 的出现次数）
        gram = norm_main[s:s + ngram]
        out.append({"fragment": gram, "pos": s,
                    "occurrences": len(pos_map.get(gram, []))})
    return out


def main():
    ap = argparse.ArgumentParser(description="连续重合片段自查（模拟连续N字规则）")
    ap.add_argument("--input", required=True, help="主文本文件（.md/.txt）")
    ap.add_argument("--ref", action="append", default=[],
                    help="参照文件（可多次传入：旧稿/往届论文/文献原文）")
    ap.add_argument("--ngram", type=int, default=DEFAULT_NGRAM,
                    help=f"连续重合判定字数（默认 {DEFAULT_NGRAM}）")
    ap.add_argument("--min-len", type=int, default=None,
                    help="报告的最小片段长度（默认等于 ngram）")
    ap.add_argument("--json", help="将 JSON 结果写入此路径")
    args = ap.parse_args()

    min_len = args.min_len or args.ngram
    try:
        main_raw = Path(args.input).read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"错误：找不到输入文件 {args.input}")
        sys.exit(1)
    main_norm = clean(main_raw)
    if len(main_norm) < args.ngram * 2:
        print(f"错误：主文本过短（规范化后 {len(main_norm)} 字），无法有效自查。")
        sys.exit(1)

    # 段边界（规范化串上的近似定位）
    para_bounds = []
    pos = 0
    for raw_para in re.split(r"\n\s*\n|\n", strip_marks(main_raw)):
        np_ = len(normalize(raw_para))
        if np_:
            para_bounds.append((pos, pos + np_))
        pos += np_

    def para_of(char_pos):
        for pi, (s, e) in enumerate(para_bounds, 1):
            if s <= char_pos < e:
                return pi
        return len(para_bounds)

    results = {"input": str(args.input), "ngram": args.ngram,
               "total_chars": len(main_norm), "internal_repeats": [],
               "ref_matches": [], "overlap_rate_percent": None,
               "disclaimer": "本地自查无互联网比对库，仅检测与本地参照文本的重合，不能替代官方查重。"}

    print("=" * 56)
    print(" 连续重合片段自查报告（本地启发式，非官方查重）")
    print("=" * 56)
    print(f" 主文本: {args.input}（规范化后 {len(main_norm)} 字，判定阈值 {args.ngram} 字连续重合）")

    # 1) 内部自我重复
    repeats = find_self_repeats(main_norm, args.ngram, min_len)
    for r in repeats:
        r["paragraph"] = para_of(r["pos"])
    results["internal_repeats"] = repeats
    if repeats:
        print(f"\n [1] 文本内部自我重复: {len(repeats)} 处")
        for r in repeats[:20]:
            print(f"  约 para{r['paragraph']}: 「{r['fragment']}…」({r['occurrences']} 次出现)")
        if len(repeats) > 20:
            print(f"  …另有 {len(repeats) - 20} 处")
    else:
        print("\n [1] 文本内部自我重复: 未发现 ✓")

    # 2) 与参照文本比对（重合率按主文位置去重：跨参照的同一主文区间只计一次）
    all_main_spans = []  # (start, end, ref_name) —— 用于去重统计
    per_ref = []
    for ref_path in args.ref:
        try:
            ref_norm = clean(Path(ref_path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            print(f"\n [2] 跳过：找不到参照文件 {ref_path}")
            continue
        if len(ref_norm) < args.ngram:
            print(f"\n [2] 跳过：参照文件过短 {ref_path}")
            continue
        ref_grams = ngram_set(ref_norm, args.ngram)
        spans = find_matches(main_norm, ref_grams, args.ngram, min_len)
        ref_name = Path(ref_path).name
        per_ref.append((ref_name, spans))
        for s, e in spans:
            all_main_spans.append((s, e, ref_name))

    for ref_name, spans in per_ref:
        if spans:
            print(f"\n [2] 与《{ref_name}》连续重合: {len(spans)} 处，共 {sum(e - s for s, e in spans)} 字")
            for s, e in spans[:20]:
                frag = main_norm[s:e]
                print(f"  主文 para{para_of(s)} ↤ {e - s} 字:「{frag[:38]}{'…' if len(frag) > 38 else ''}」")
            if len(spans) > 20:
                print(f"  …另有 {len(spans) - 20} 处")
        else:
            print(f"\n [2] 与《{ref_name}》连续重合: 未发现 ✓")

    # 跨参照去重求和
    if all_main_spans:
        dedup = merge_spans([(s, e) for s, e, _ in all_main_spans], 1)
        total_hit = sum(e - s for s, e in dedup)
    else:
        total_hit = 0
    overlap_rate = total_hit / max(len(main_norm), 1) * 100
    results["ref_matches"] = [{
        "ref": name, "count": len(spans),
        "total_chars": sum(e - s for s, e in spans),
        "spans": [{"paragraph": para_of(s), "length": e - s,
                   "fragment": main_norm[s:min(e, s + 60)]} for s, e in spans[:50]],
    } for name, spans in per_ref]
    results["overlap_rate_percent"] = round(overlap_rate, 2)
    print("-" * 56)
    print(f" 与参照文本合计重合率（按主文位置去重）: {overlap_rate:.2f}%（按 {args.ngram} 字连续口径）")
    print(f" {results['disclaimer']}")

    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        print(f"JSON 已写入: {args.json}")


if __name__ == "__main__":
    main()
