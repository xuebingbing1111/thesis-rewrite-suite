#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AIGC 腔调本地启发式预估工具（thesis-rewrite-suite）。

基于文本统计特征估算"AI 腔"风险，输出 0-100 分与逐段问题标注。
纯标准库实现，无第三方依赖；jieba 可选安装（存在时用词级统计，缺失时退化为字符级）。

评分维度（详见 references/strategies.md 第八节）：
  1. 模板连接词密度     权重 0.25
  2. AI 高频短语命中    权重 0.20
  3. 句长均匀度         权重 0.20
  4. 排比结构密度       权重 0.10
  5. 段落长度均匀度     权重 0.10
  6. 轻冗余缺失度       权重 0.10
  7. 词汇多样性异常     权重 0.05

用法：
  python aigc_estimate.py --input 论文.md
  python aigc_estimate.py --text "待检测的一段文字..."
  python aigc_estimate.py --input 论文.md --json out.json

声明：本地启发式预估与知网/维普/朱雀等官方系统不同源，分数仅用于定位表达问题
（模板腔、句长机械、套话偏多等），是诊断参考而非必须达成的目标。
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

# ---------- 特征词表 ----------
TRANSITIONS = [
    "首先", "其次", "再者", "最后", "此外", "另外", "同时", "综上所述", "由此可见",
    "值得注意的是", "需要指出的是", "不可否认", "总而言之", "概括来说", "简而言之",
    "换句话说", "不难看出", "必须承认", "诚然", "毫无疑问", "不言而喻", "众所周知",
    "一方面", "另一方面",
]
PHRASES = [
    "旨在", "致力于", "具有重要意义", "发挥了重要作用", "发挥重要作用", "起到了关键作用",
    "提供了有力支撑", "奠定坚实基础", "奠定基础", "为……提供了有效方案", "提供了有效方案",
    "具有重要意义和深远影响", "在很大程度上", "至关重要", "行之有效", "应运而生",
    "应势而生", "蓬勃发展", "日新月异", "保驾护航", "添砖加瓦", "深度融合", "赋能",
]
HEDGES = [  # 缓冲词：人写学术文本的自然"松动"，完全缺失反而可疑
    "通常", "往往", "在一定程度上", "一般而言", "总体来看", "相对", "较为",
    "也会", "大体", "多数情况下", "某种程度上",
]
PARALLEL_PATTERNS = [
    r"一是.{2,40}二是", r"（一）.{2,40}（二）", r"其一.{2,40}其二",
    r"(?:(?:显|表|说|证|反|揭)示[，：])", r"(?:(?:可|不)以(?:看|发现)出)",
]

SENT_SPLIT = re.compile(r"[。！？；!?;]")
CLAUSE_SPLIT = re.compile(r"[，、,]")
MD_MARKS = re.compile(r"\[P\d+\]|\[TABLE-\d+\][^\n]*|^[ \t]*#+[ \t]*", re.M)


def strip_marks(text):
    """剥离段落编号/表格占位/Markdown 标题标记，避免污染统计。"""
    return MD_MARKS.sub("", text)

W_WEIGHTS = {
    "transitions": 0.25, "phrases": 0.20, "sent_len": 0.20, "parallel": 0.10,
    "para_len": 0.10, "hedge": 0.10, "ttr": 0.05,
}


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def try_jieba():
    try:
        import jieba  # noqa
        return True
    except ImportError:
        return False


def split_sentences(text):
    sents = [s for s in SENT_SPLIT.split(text) if len(s.strip()) >= 4]
    return sents


def char_ttr(text):
    """字符 bigram 去重率（无 jieba 时的多样性代理）。"""
    grams = [text[i:i + 2] for i in range(len(text) - 1)]
    if not grams:
        return 0.5
    return len(set(grams)) / len(grams)


def word_ttr(text):
    try:
        import jieba
        words = [w for w in jieba.cut(text) if w.strip()]
        if not words:
            return 0.5
        return len(set(words)) / len(words)
    except ImportError:
        return char_ttr(text)


def score_transitions(text, n_chars):
    """按出现总次数计密度（同一种连接词重复出现也要累计，不能只数词种数）。"""
    counts = sum(text.count(w) for w in TRANSITIONS)
    d = counts / max(n_chars / 1000, 0.001)
    hits = [w for w in TRANSITIONS if w in text]
    return clamp((d - 1.0) / 4.0 * 100), hits


def score_phrases(text, n_chars):
    hits = [w for w in PHRASES if w in text]
    counts = sum(text.count(w) for w in PHRASES)
    d = counts / max(n_chars / 1000, 0.001)
    return clamp(d / 3.0 * 100), hits


def score_sent_len(sents):
    lens = [len(s.strip()) for s in sents]
    if len(lens) < 4:
        return 30.0, 0.0
    cv = statistics.pstdev(lens) / max(statistics.mean(lens), 1)
    s = clamp((0.70 - cv) / 0.35 * 100)
    return s, cv


def score_parallel(text, n_chars):
    n = 0
    for pat in PARALLEL_PATTERNS:
        n += len(re.findall(pat, text))
    d = n / max(n_chars / 1000, 0.001)
    return clamp(d / 2.5 * 100), n


def score_para_len(paras):
    lens = [len(p) for p in paras if len(p) >= 40]
    if len(lens) < 3:
        return 30.0, 0.0
    cv = statistics.pstdev(lens) / max(statistics.mean(lens), 1)
    s = clamp((0.60 - cv) / 0.30 * 100)
    return s, cv


def score_hedge(text, n_chars):
    counts = sum(text.count(w) for w in HEDGES)
    d = counts / max(n_chars / 1000, 0.001)
    return clamp((3.0 - d) / 3.0 * 100), counts


def score_ttr(text):
    try:
        ttr = word_ttr(text)
    except Exception:
        ttr = char_ttr(text)
    if 0.35 <= ttr <= 0.68:
        return 0.0, ttr
    if ttr < 0.35:
        return clamp((0.35 - ttr) / 0.35 * 100), ttr
    return clamp((ttr - 0.68) / 0.32 * 100), ttr


def analyze_paragraph(p):
    """单段细粒度诊断，用于逐段标注（连接词/短语按实际出现次数统计）。"""
    issues = []
    if len(p) < 50:
        return issues
    tr_counts = {w: p.count(w) for w in TRANSITIONS if p.count(w)}
    ph_counts = {w: p.count(w) for w in PHRASES if p.count(w)}
    tr_total = sum(tr_counts.values())
    ph_total = sum(ph_counts.values())
    sents = split_sentences(p)
    lens = [len(s) for s in sents] or [len(p)]
    cv = statistics.pstdev(lens) / max(statistics.mean(lens), 1) if len(lens) >= 2 else 0.5
    n_chars = len(p)
    if tr_total:
        issues.append(f"模板连接词 {tr_total} 次：{('、'.join(list(tr_counts)[:5]))}")
    if ph_total:
        issues.append(f"AI 高频短语 {ph_total} 次：{('、'.join(list(ph_counts)[:5]))}")
    if len(lens) >= 3 and cv < 0.35:
        issues.append(f"句长过于均匀（CV={cv:.2f}），建议制造长短句节奏")
    d_hedge = sum(p.count(w) for w in HEDGES) / max(n_chars / 1000, 0.001)
    if len(p) > 200 and d_hedge == 0:
        issues.append("长段落完全缺失缓冲词（通常/往往/在一定程度上），显得过于'斩钉截铁'")
    return issues


P_NO = re.compile(r"^\s*(?:#+\s*)?\[P(\d+)\]\s*(.*)$", re.S)


def analyze(text, with_segments=False):
    """整篇分析。保留原文 [Pn] 编号（无编号时按顺序兜底），确保逐段结果
    与 extract_docx_text.py 的段落索引对齐，供改写档案与回写使用。"""
    paras = []
    seq = 0
    for raw in re.split(r"\n\s*\n|\n", text):
        raw = raw.strip()
        if not raw:
            continue
        seq += 1
        m = P_NO.match(raw)
        if m:
            p_no = int(m.group(1))
            body = strip_marks(m.group(2))
        else:
            p_no = seq
            body = strip_marks(raw)
        if body:
            paras.append((p_no, body))
    full = "".join(b for _, b in paras)
    n_chars = len(full)
    sents = split_sentences(full)

    s_tr, tr_hits = score_transitions(full, n_chars)
    s_ph, ph_hits = score_phrases(full, n_chars)
    s_len, cv = score_sent_len(sents)
    s_para, pcv = score_parallel(full, n_chars)
    s_plen, para_cv = score_para_len([b for _, b in paras])
    s_hedge, hedge_n = score_hedge(full, n_chars)
    s_ttr, ttr = score_ttr(full)  # 用清洗后的正文计算，避免 [Pn]/标记污染多样性统计

    dims = {
        "transitions": s_tr, "phrases": s_ph, "sent_len": s_len, "parallel": s_para,
        "para_len": s_plen, "hedge": s_hedge, "ttr": s_ttr,
    }
    total = sum(dims[k] * W_WEIGHTS[k] for k in W_WEIGHTS)

    para_notes = []
    segments = []
    for p_no, p in paras:
        issues = analyze_paragraph(p)
        if issues:
            para_notes.append({"paragraph": p_no, "preview": p[:40], "issues": issues})
        if with_segments and len(p) >= 50:  # 短段（<50字，如标题/图注）不进逐段评分
            # 单段小评分（同一套维度在段粒度上的快速近似）
            n_ = len(p)
            s_tr, _ = score_transitions(p, n_)
            s_ph, _ = score_phrases(p, n_)
            s_len, _ = score_sent_len(split_sentences(p))
            s_hedge, _ = score_hedge(p, n_)
            seg_score = round(s_tr * 0.35 + s_ph * 0.30 + s_len * 0.20 + s_hedge * 0.15, 1)
            segments.append({"paragraph": p_no, "chars": n_, "score": seg_score,
                             "level": "低" if seg_score < 40 else ("中" if seg_score < 60 else "高")})

    level = "低风险" if total < 40 else ("中风险" if total < 60 else "高风险")
    advice = {
        "低风险": "整体自然度尚可，按逐段标注微调即可，不必为降分而改写。",
        "中风险": "结合逐段标注定位问题，只对确有模板腔/空话的段落做定向精修。",
        "高风险": "较多段落存在模板化特征，优先按 P0 策略重写确有问题的段落，不要逐词替换。",
    }[level]

    return {
        "score": round(total, 1), "level": level, "advice": advice,
        "dims": {k: round(v, 1) for k, v in dims.items()},
        "stats": {
            "chars": n_chars, "paragraphs": len(paras), "sentences": len(sents),
            "transition_hits": tr_hits[:10], "phrase_hits": ph_hits[:10],
            "sent_len_cv": round(cv, 3), "para_len_cv": round(para_cv, 3),
            "hedge_per_1k": round(hedge_n / max(n_chars / 1000, 0.001), 2),
            "ttr": round(ttr, 3),
        },
        "paragraph_notes": para_notes,
        "segments": segments,
        "disclaimer": "本地启发式预估，与知网/维普/朱雀等官方系统不同源，仅供改写方向参考，以学校指定查重系统为准。分数只用于定位表达问题，不是必须达成的目标；不同学科文体差异较大，请结合逐段标注人工判断。",
    }


def render(r):
    names = {
        "transitions": "模板连接词密度", "phrases": "AI高频短语命中",
        "sent_len": "句长均匀度", "parallel": "排比结构密度",
        "para_len": "段落长度均匀度", "hedge": "轻冗余缺失", "ttr": "词汇多样性异常",
    }
    lines = [
        "=" * 56,
        " AIGC 腔调本地预估报告（启发式，非官方检测结果）",
        "=" * 56,
        f" 总分: {r['score']} / 100   等级: {r['level']}",
        f" 建议: {r['advice']}",
        "-" * 56,
        " 维度得分:",
    ]
    for k, name in names.items():
        bar = "#" * int(r["dims"][k] // 5)
        lines.append(f"   {name:　<10}{r['dims'][k]:6.1f}  {bar}")
    st = r["stats"]
    lines += [
        "-" * 56,
        f" 统计: {st['chars']}字 / {st['paragraphs']}段 / {st['sentences']}句",
        f" 句长CV={st['sent_len_cv']}  段长CV={st['para_len_cv']}  缓冲词={st['hedge_per_1k']}/千字  TTR={st['ttr']}",
    ]
    if r["paragraph_notes"]:
        lines.append("-" * 56)
        lines.append(" 逐段问题标注:")
        for pn in r["paragraph_notes"]:
            lines.append(f"  [段{pn['paragraph']}] {pn['preview']}…")
            for it in pn["issues"]:
                lines.append(f"      - {it}")
    lines.append("-" * 56)
    lines.append(f" {r['disclaimer']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="AIGC 腔调本地启发式预估")
    ap.add_argument("--input", help="待检测文件（.md/.txt）")
    ap.add_argument("--text", help="直接传入待检测文本")
    ap.add_argument("--segments", action="store_true",
                    help="额外输出逐段分数（供整篇改写档案使用）")
    ap.add_argument("--json", help="将 JSON 结果写入此路径")
    args = ap.parse_args()

    if args.input:
        text = Path(args.input).read_text(encoding="utf-8")
    elif args.text:
        text = args.text
    else:
        text = sys.stdin.read()
    if len(text.strip()) < 100:
        print("文本过短（<100字），无法有效评估。")
        sys.exit(1)

    r = analyze(text, with_segments=args.segments)
    print(render(r))
    if args.segments and r.get("segments"):
        print("-" * 56)
        print(" 逐段分数（仅列出中高风险段，'低'级别段已省略）:")
        for seg in r["segments"]:
            if seg["level"] != "低":
                print(f"  [段{seg['paragraph']}] {seg['chars']}字  {seg['score']}分  {seg['level']}风险")
    if args.json:
        Path(args.json).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入: {args.json}")


if __name__ == "__main__":
    main()
