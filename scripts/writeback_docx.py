#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把改写稿回写到原 Word 文档（thesis-rewrite-suite 改写流程的交付环节）。

原理：extract_docx_text.py 提取时为每个内容块生成了编号 [Pn]（见 段落索引.json）。
本脚本把改写稿中 [Pn] 对应的新文本原位写回 docx 的同一段落。

安全机制：
  1. 开工校验：段落索引.json 的记录文本与当前 docx 逐段核对；失配段落跳过回写并列入
     人工复核，失配超过 10% 时整体拒绝回写（提示对当前文档重新提取），防止旧索引写错位置
  2. 自动备份：若输出路径与原文档相同，回写前自动生成带时间戳的备份副本
  3. 格式保护：
     - 单一格式段落 → 正常回写（保留段落样式与首 run 格式）
     - 段内含上标引用（[n] 上标 run）且新文本含引用标记 → 按标记拆分回写，保留上标格式
     - 段内混合格式（局部加粗/斜体/字号不一致）→ 跳过回写并列入人工复核清单
     - 含图片/公式/对象（drawing/pict/object/oMath）→ 跳过回写
  4. --dry-run 只预览变更清单，不产生任何输出文件

用法：
  python writeback_docx.py --docx 原论文.docx --index 段落索引.json \
      --rewritten 改写稿.md --output 改写后.docx [--dry-run]

依赖：python-docx（pip install python-docx）
"""
import argparse
import json
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

try:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph
except ImportError:
    print("缺少 python-docx：请先执行 pip install python-docx")
    sys.exit(1)

P_MARK = re.compile(r"^\s*(?:#+\s*)?\[P(\d+)\]\s*(.*)$")
CITE_MARK = re.compile(r"\[\d+(?:[-,，]\d+)*\]")
CITE_SPLIT = re.compile(r"(\[\d+(?:[-,，]\d+)*\])")  # 带捕获组：split 时保留引用标记
SUP_CITE = re.compile(r"\[\d+(?:[-,，]\d+)*\]")      # 上标 run 的文本须完全匹配此形式才算"引用上标"
TABLE_MARK = re.compile(r"^\[TABLE-\d+\]")


def norm_ws(s):
    """去空白比较（Word 自动更正/空格差异容忍）。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def run_sig(r):
    """run 的格式签名：用于检测段内混合格式（含颜色与高亮）。"""
    f = r.font
    color = None
    try:
        color = str(f.color.rgb) if (f.color and f.color.rgb) else None
    except Exception:
        color = "error"
    hl = None
    try:
        hl = str(f.highlight_color) if f.highlight_color else None
    except Exception:
        hl = "error"
    return (bool(r.bold), bool(r.italic), bool(f.superscript), bool(f.underline),
            f.name, f.size.pt if f.size else None, color, hl)


def parse_rewritten(path):
    """解析改写稿：逐行扫描。

    - 行首 [Pn] 开启新段落（无论前面是否有空行——单换行排版同样正确解析）
    - 无标记的后续行并入当前段（支持一个段落写在多行）
    - 空行是段落边界；但空行之后若出现"无 [Pn]、非表格行"，仍并入上一个段落
      （兼容段内空行的 Markdown 排版）
    - [TABLE-n] 占位行是硬边界：结束当前段并清空续行归属（其后无标记行不再并回前段）
    - 重复 [Pn] 直接报错；空内容段落警告并单独返回 empty_nos（不与缺失混淆）

    返回：(out{段落号: 文本}, empty_nos{空内容段落号集合})
    """
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    empty_nos = set()
    current_no = None
    last_no = None  # 最近一个已收尾的段落号：空行后的"无标记行"并入它
    buf = []

    def flush():
        nonlocal current_no, buf, last_no
        if current_no is None:
            buf = []
            return
        body = "".join(buf).strip()
        if body:
            if current_no in out:
                print(f"错误：改写稿中 [P{current_no}] 出现多次，无法确定唯一内容。")
                sys.exit(1)
            out[current_no] = body
            last_no = current_no
        else:
            empty_nos.add(current_no)
            print(f"警告：改写稿中 [P{current_no}] 内容为空，按「跳过该段」处理（原样保留）。")
        current_no = None
        buf = []

    for line in text.splitlines():
        m = P_MARK.match(line)
        if m:
            flush()
            current_no = int(m.group(1))
            first = m.group(2).strip()
            buf = [first] if first else []
            continue
        s = line.strip()
        if TABLE_MARK.match(s):
            flush()
            last_no = None  # 表格占位是硬边界：其后无标记行不再并回前段
            continue
        if current_no is not None:
            s2 = re.sub(r"^#+\s*", "", s)
            buf.append(s2)
            continue
        if not s:
            continue  # 空行：边界，等待下一个 [Pn] 或上一段续行
        if last_no is not None:
            # 空行后的无标记行：视为上一段的续行（段内空行的 Markdown 排版）
            out[last_no] = (out.get(last_no, "") + s).strip()
            continue
        continue  # 第一个 [Pn] 之前的前言/说明行忽略
    flush()
    return out, empty_nos


def write_paragraph_text(p, new_text, stats, details, body_no, old_text=""):
    """按段落的格式复杂度选择安全的回写方式。"""
    # 对象检测（namespace 查询，比 XML 字符串匹配稳妥）
    for tag in ("w:drawing", "w:pict", "w:object", "m:oMath"):
        if p._element.findall(".//" + qn(tag)):
            stats["skipped_object"] += 1
            details.append((body_no, "含图片/公式/对象", "跳过，需人工处理"))
            return
    if not p.runs:
        # 段落无直接 run（文字在超链接/域等结构中）→ 无法安全替换，跳过
        stats["skipped_mixed"] += 1
        details.append((body_no, "段落文字不在直接 run 中（超链接/域等）", "跳过，需人工处理"))
        return

    nonempty = [r for r in p.runs if r.text.strip()]
    sigs = {run_sig(r) for r in nonempty}
    # 上标分类：只有上标文本形如 [n]/[1-3]/[1,2] 才算"引用上标"；
    # m²、R²、10⁻³ 等数学/单位上标不属于引用，按普通格式差异处理
    sup_cite_runs = [r for r in nonempty
                     if r.font.superscript and SUP_CITE.fullmatch(r.text.strip() or "")]
    other_sup = [r for r in nonempty if r.font.superscript
                 and not SUP_CITE.fullmatch(r.text.strip() or "")]
    has_cite = bool(CITE_MARK.search(new_text))

    # 情形 1：段落含非引用上标（数学/单位上标）→ 改写稿纯文本无法表达，跳过
    if other_sup:
        stats["skipped_sup_other"] += 1
        details.append((body_no, "段落含非引用上标（m²、R² 等数学/单位上标）", "跳过，需人工处理"))
        return

    # 情形 2：段内混合格式（非引用上标 run 之外还有 ≥2 种格式）→ 跳过，人工复核
    plain_sigs = {run_sig(r) for r in nonempty if not r.font.superscript}
    if len(plain_sigs) > 1:
        stats["skipped_mixed"] += 1
        details.append((body_no, "混合格式（局部加粗/斜体/字号/颜色不一致）", "跳过，需人工处理"))
        return

    # 情形 3：原有上标引用，新文本也含引用标记 → 按标记拆分，保留上标格式
    if sup_cite_runs and has_cite:
        sup_run = sup_cite_runs[0]
        for r in p.runs:
            r.text = ""
        parts = CITE_SPLIT.split(new_text)  # [普通, 引用, 普通, 引用, ...]（捕获组保留标记）
        for part in parts:
            if not part:
                continue
            r = p.add_run(part)
            if CITE_MARK.fullmatch(part):
                _copy_font(r, sup_run, superscript=True)
            else:
                _copy_font(r, nonempty[0])
        stats["replaced_sup"] += 1
        details.append((body_no, old_text[:20], new_text[:20]))
        return

    # 情形 4：原有上标引用，新文本已不含引用标记 → 上标无法安置，跳过
    if sup_cite_runs:
        stats["skipped_mixed"] += 1
        details.append((body_no, "原文含上标引用[n]，改写稿已不含引用标记", "跳过，需人工处理"))
        return

    # 情形 5：单一格式段落 → 正常回写
    # 承接 run 优先取第一个"非空 run"（避免段落开头存在空格式 run 时新文本套错格式）
    nonempty_all = [r for r in p.runs if r.text.strip()] or p.runs
    target_elm = nonempty_all[0]._element  # 注意：p.runs 每次访问重新生成包装对象，
    nonempty_all[0].text = new_text       # 身份判断必须比较底层 lxml 元素而非包装对象
    for r in p.runs:
        if r._element is not target_elm:
            r.text = ""
    stats["replaced"] += 1
    details.append((body_no, old_text[:20], new_text[:20]))


def _copy_font(r, template_run, superscript=None):
    """从模板 run 复制字体属性到新 run（字体/字号/加粗/斜体/下划线/颜色/高亮/上下标）。"""
    import copy
    from docx.oxml.ns import qn
    f, tf = r.font, template_run.font
    f.name = tf.name
    f.size = tf.size
    f.bold = tf.bold
    f.italic = tf.italic
    f.underline = tf.underline
    try:
        if tf.color and tf.color.rgb:
            f.color.rgb = tf.color.rgb
    except Exception:
        pass
    try:
        f.highlight_color = tf.highlight_color
    except Exception:
        pass
    if superscript is not None:
        f.superscript = superscript
    rPr = r._element.get_or_add_rPr()
    rf_src = template_run._element.find(qn("w:rPr"))
    if rf_src is not None:
        rf_old = rPr.find(qn("w:rFonts"))
        if rf_old is not None:
            rPr.remove(rf_old)
        rf_new = rf_src.find(qn("w:rFonts"))
        if rf_new is not None:
            rPr.append(copy.deepcopy(rf_new))


def main():
    ap = argparse.ArgumentParser(description="改写稿回写原 docx（保留格式，含安全校验与备份）")
    ap.add_argument("--docx", required=True, help="原论文 docx")
    ap.add_argument("--index", required=True, help="提取时的段落索引 json")
    ap.add_argument("--rewritten", required=True, help="改写稿 md（含 [Pn] 编号）")
    ap.add_argument("--output", required=True, help="输出 docx 路径")
    ap.add_argument("--dry-run", action="store_true", help="只预览变更清单，不写任何文件")
    args = ap.parse_args()

    records = json.loads(Path(args.index).read_text(encoding="utf-8"))
    by_no = {r["no"]: r for r in records}
    rewritten, empty_nos = parse_rewritten(args.rewritten)
    if not rewritten and not empty_nos:
        print("错误：改写稿中未找到任何 [Pn] 编号段落，无法回写。")
        print("提示：改写稿必须为每个待回写段落保留 [Pn] 标记（每段一个），否则无法自动回写。")
        sys.exit(1)

    doc = Document(args.docx)

    # ---------- 安全校验 1：索引与当前 docx 逐段核对 ----------
    # 任何失配段落都会在回写阶段被跳过（绝不按错位编号写入）；
    # 失配比例超过 10% 时整体拒绝，提示重新提取。
    mismatch, mismatch_nos, checked = [], set(), 0
    no = 0
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            p = Paragraph(child, doc)
            if not p.text.strip():
                continue  # 空段不编号（与 extract 口径一致）
            no += 1
            rec = by_no.get(no)
            if rec is None:
                mismatch.append((no, "索引中缺失", p.text.strip()[:20]))
                mismatch_nos.add(no)
                continue
            checked += 1
            if norm_ws(rec.get("text")) != norm_ws(p.text.strip()):
                mismatch.append((no, "文本不一致", p.text.strip()[:20]))
                mismatch_nos.add(no)
        elif child.tag == qn("w:tbl"):
            no += 1
    if checked and len(mismatch) / checked > 0.1:
        print(f"错误：段落索引与当前文档不匹配（{len(mismatch)}/{checked} 段对不上），")
        print("很可能是原文档在提取后被修改过。请对当前文档重新运行 extract_docx_text.py 后再回写。")
        for n_, why, prev in mismatch[:10]:
            print(f"  [P{n_}] {why}: {prev}…")
        sys.exit(1)
    if mismatch:
        print(f"⚠️ 索引存在 {len(mismatch)} 处失配（详情见下），对应段落本次将【跳过回写】并列入人工复核：")
        for n_, why, prev in mismatch[:15]:
            print(f"  [P{n_}] {why}: {prev}…")

    # ---------- 安全校验 2：输出路径 == 原文档时自动备份 ----------
    backup_path = None
    if Path(args.output).resolve() == Path(args.docx).resolve() and not args.dry_run:
        ts = time.strftime("%Y%m%d-%H%M%S")
        backup_path = Path(args.docx).with_name(f"{Path(args.docx).stem}.backup-{ts}{Path(args.docx).suffix}")
        shutil.copy2(args.docx, backup_path)
        print(f"已自动备份原文档 -> {backup_path}")

    # ---------- 回写 ----------
    stats = {"replaced": 0, "replaced_sup": 0, "identical": 0, "skipped_table": 0,
             "skipped_object": 0, "skipped_mixed": 0, "skipped_sup_other": 0,
             "skipped_index_mismatch": 0, "missing_in_rewritten": 0,
             "empty_in_rewritten": 0}
    details = []

    body_no = 0
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            p = Paragraph(child, doc)
            if not p.text.strip():
                continue  # 空段不编号（与 extract 口径一致）
            body_no += 1
            new_text = rewritten.get(body_no)
            if new_text is None:
                if body_no in empty_nos:
                    stats["empty_in_rewritten"] += 1
                else:
                    stats["missing_in_rewritten"] += 1
                continue
            if body_no in mismatch_nos:
                # 索引失配的段落绝不写入（防止把改写文本写进错误位置）
                stats["skipped_index_mismatch"] += 1
                details.append((body_no, "索引失配段落", "跳过回写，需人工处理"))
                continue
            old_text = p.text.strip()
            if norm_ws(old_text) == norm_ws(new_text):
                stats["identical"] += 1
                continue
            # dry-run 与真实回写走同一条路径判定（dry-run 只是不保存文件），
            # 保证预览统计（上标保护/混合格式跳过等）与真实执行一致
            write_paragraph_text(p, new_text, stats, details, body_no, old_text)
        elif child.tag == qn("w:tbl"):
            body_no += 1
            stats["skipped_table"] += 1

    if not args.dry_run:
        doc.save(args.output)

    # ---------- 报告 ----------
    print("=" * 56)
    print(" docx 回写报告" + ("（dry-run 预览，未写任何文件）" if args.dry_run else ""))
    print("=" * 56)
    print(f" 普通回写     : {stats['replaced']}")
    print(f" 上标保护回写 : {stats['replaced_sup']}（[n] 引用上标格式已保留）")
    print(f" 未改动       : {stats['identical']}（改写稿与原文一致）")
    print(f" 改写稿缺失   : {stats['missing_in_rewritten']}（原样保留）")
    print(f" 空标记段落   : {stats['empty_in_rewritten']}（改写稿中 [Pn] 内容为空，原样保留）")
    print(f" 混合格式跳过 : {stats['skipped_mixed']}（局部加粗/斜体/字号/颜色不一致，需人工处理）")
    print(f" 非引用上标   : {stats['skipped_sup_other']}（m²、R² 等数学/单位上标，需人工处理）")
    print(f" 索引失配跳过 : {stats['skipped_index_mismatch']}（绝不按错位编号写入）")
    print(f" 含对象跳过   : {stats['skipped_object']}（图片/公式段落，需人工处理）")
    print(f" 表格跳过     : {stats['skipped_table']}（表格内容需人工核对）")
    if args.dry_run:
        for no_, old, new in details[:15]:
            print(f"  [P{no_}] {old}… -> {new}…")
        print("（dry-run 预览结束，未产生输出文件）")
    else:
        manual = (stats["skipped_mixed"] + stats["skipped_object"] + stats["skipped_table"]
                  + stats["skipped_index_mismatch"] + stats["skipped_sup_other"])
        if manual:
            print(f" ⚠️ 共 {manual} 处需人工复核（清单见上），请逐处确认。")
        if backup_path:
            print(f" 原文档备份: {backup_path}（不满意可随时回滚）")
        print(f"OK -> {args.output}")
        print("提示：回写后在 Word 中全选按 F9 更新目录页码。")


if __name__ == "__main__":
    main()
