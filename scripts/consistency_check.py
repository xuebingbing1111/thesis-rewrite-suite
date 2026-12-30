#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全文一致性校验（thesis-rewrite-suite 改写流程的安全网）。

比对"原文"与"改写稿"，确保改写没有破坏任何不可变内容：
  1. 数字清单 diff：原文中的所有数字（含小数/百分号/千分位）在改写稿中必须存在
  2. 引用标记 diff：[n] 标记集合与出现次数一致
  3. 术语表核对：术语在改写稿中的出现次数不得减少（术语表自动提取 + 可手动补充）
  4. 术语漂移检测：改写稿中出现"原文术语的疑似变体"（编辑距离≤2 的陌生词）时提示人工确认

用法：
  python consistency_check.py --orig 原文.md --rewritten 改写稿.md --terms 术语.txt
  python consistency_check.py --orig 原文.md --rewritten 改写稿.md --auto-terms

纯标准库实现。
"""
import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?%?")
CITE_RE = re.compile(r"\[\d+(?:[-,，]\d+)*\]")

# 英文/专名候选：仅提取"像专名的词"，普通小写英文词（method/results/data）不算术语
TERM_CANDIDATE_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{1,}")

# 常见无信息量英文词（不进术语表）
STOP_EN = {"the", "and", "for", "with", "from", "this", "that", "are", "was",
           "have", "has", "can", "may", "not", "but", "also", "into", "than",
           "its", "based", "using"}


def looks_like_term(w):
    """专名特征判定：全大写缩写/驼峰/含数字/连字符混合，普通小写词不算。"""
    if w.lower() in STOP_EN:
        return False
    if re.search(r"\d", w):
        return True
    if "-" in w and re.search(r"[A-Z]", w):
        return True
    return sum(1 for c in w if c.isupper()) >= 2


def load(p):
    return Path(p).read_text(encoding="utf-8")


def strip_md(text):
    """去掉段落编号标记与表格占位（不影响正文比对）。"""
    text = re.sub(r"\[P\d+\]", "", text)
    text = re.sub(r"\[TABLE-\d+\][^\n]*", "", text)
    return text


def auto_terms(orig, top=80):
    cands = [w for w in TERM_CANDIDATE_RE.findall(orig) if looks_like_term(w)]
    counted = Counter(cands)
    # 出现≥2次的专名视为术语
    return [w for w, c in counted.most_common(top) if c >= 2]


def main():
    ap = argparse.ArgumentParser(description="改写前后一致性校验")
    ap.add_argument("--orig", required=True, help="原文（提取后的 md）")
    ap.add_argument("--rewritten", required=True, help="改写稿 md")
    ap.add_argument("--terms", help="术语表文件（每行一个术语）")
    ap.add_argument("--auto-terms", action="store_true",
                    help="从原文自动提取英文术语补充校验")
    ap.add_argument("--json", help="结果写入 JSON")
    args = ap.parse_args()

    orig = strip_md(load(args.orig))
    rew = strip_md(load(args.rewritten))
    problems, warnings = [], []

    # ---------- 1. 数字清单 ----------
    orig_nums = Counter(NUM_RE.findall(orig))
    rew_nums = Counter(NUM_RE.findall(rew))
    lost = {n: c for n, c in orig_nums.items() if rew_nums[n] < c}
    gained = {n: c for n, c in rew_nums.items() if orig_nums[n] < c}
    if lost:
        problems.append(f"缺失/减少的数字（改写中弄丢了数据！）: {lost}")
    if gained:
        warnings.append(f"新增的数字（确认是否手误或单位拆分）: {gained}")

    # ---------- 2. 引用标记 ----------
    orig_cites = Counter(CITE_RE.findall(orig))
    rew_cites = Counter(CITE_RE.findall(rew))
    cite_lost = {c: (orig_cites[c], rew_cites[c]) for c in orig_cites
                 if rew_cites[c] < orig_cites[c]}
    cite_gained = {c: (orig_cites[c], rew_cites[c]) for c in rew_cites
                   if orig_cites[c] < rew_cites[c]}
    if cite_lost:
        problems.append(f"引用标记丢失/减少: {cite_lost}")
    if cite_gained:
        warnings.append(f"引用标记新增: {cite_gained}")

    # ---------- 3. 术语核对 ----------
    # 硬门槛只认人工术语表（--terms）；自动提取的专名（--auto-terms）仅作警告
    manual_terms, auto_list = [], []
    if args.terms:
        manual_terms += [t.strip() for t in load(args.terms).splitlines() if t.strip()]
    if args.auto_terms:
        auto_list = auto_terms(orig)
    drift_hits = []
    for t in set(manual_terms):
        o, r = orig.count(t), rew.count(t)
        if r < o:
            problems.append(f"术语「{t}」出现次数减少: {o} -> {r}")
    for t in set(auto_list) - set(manual_terms):
        o, r = orig.count(t), rew.count(t)
        if r < o:
            warnings.append(f"自动提取专名「{t}」出现次数减少（请人工确认是否允许）: {o} -> {r}")

    # 术语漂移：改写稿中出现原文没有、与已知专名编辑距离近的英文词
    known = set(t.lower() for t in manual_terms) | set(a.lower() for a in auto_list) \
        | set(k.lower() for k in TERM_CANDIDATE_RE.findall(orig))
    for w in set(TERM_CANDIDATE_RE.findall(rew)):
        wl = w.lower()
        if wl in known or wl in STOP_EN or len(w) < 6 or not looks_like_term(w):
            continue
        for k in known:
            if not k or wl == k:
                continue
            if abs(len(k) - len(w)) <= 2 and difflib.SequenceMatcher(None, wl, k).ratio() > 0.85:
                drift_hits.append((w, k))
                break
    if drift_hits:
        warnings.append(f"疑似术语变体（确认是否同义漂移，如 RF↔随机森林混用）: {drift_hits[:10]}")

    # ---------- 汇总 ----------
    ok = not problems
    lines = ["=" * 56, " 一致性校验报告", "=" * 56]
    lines.append(f" 原文 {len(orig)} 字 → 改写稿 {len(rew)} 字")
    lines.append(f" 数字项: 原文 {len(orig_nums)} 种 / 改写稿 {len(rew_nums)} 种")
    lines.append(f" 引用标记: 原文 {sum(orig_cites.values())} 个 / 改写稿 {sum(rew_cites.values())} 个")
    lines.append(f" 校验术语: 人工术语表 {len(set(manual_terms))} 个 / 自动专名 {len(set(auto_list))} 个")
    lines.append("-" * 56)
    for p in problems:
        lines.append(f" ❌ {p}")
    for w in warnings:
        lines.append(f" ⚠️  {w}")
    if ok and not warnings:
        lines.append(" ✅ 全部通过：数字/引用/术语与原文一致")
    lines.append("-" * 56)
    print("\n".join(lines))

    if args.json:
        Path(args.json).write_text(json.dumps({
            "ok": ok, "problems": problems, "warnings": warnings,
            "terms_checked": len(set(manual_terms)) + len(set(auto_list)),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入: {args.json}")
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
