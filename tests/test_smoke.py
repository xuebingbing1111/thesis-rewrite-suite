# -*- coding: utf-8 -*-
"""Thesis Rewrite Suite 端到端冒烟测试。

用一份合成的小论文跑通：docx 提取 → AIGC 预估 → 重复自查 → 引用检查 →
一致性校验 → 改写稿回写（含 dry-run 与自动备份）。

运行：
    python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

ORIGINAL_P2 = (
    "首先，随着大数据技术的快速发展，数据挖掘在诸多领域发挥着重要作用。"
    "其次，传统的分析方法难以满足实际需求，因此本文旨在构建一套有效的分析框架，"
    "为相关研究提供有力支撑。综上所述，本研究具有重要意义。"
)
ORIGINAL_P3 = (
    "实验收集了57444条样本，经过预处理后保留51200条，"
    "模型在测试集上的宏F1达到0.9123，准确率为91.23%。"
)
ORIGINAL_P5 = "本文采用随机森林与XGBoost两种模型进行对比，并使用五折交叉验证评估稳定性。"
REWRITTEN_P2 = (
    "数据挖掘在诸多领域得到应用，但传统分析方法面对大规模数据时往往力不从心。"
    "为回应这一需求，本文尝试搭建一套可落地的分析框架，并结合已有研究展开验证。"
)


def run_script(name, *args):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def build_sample_docx(path):
    """构造一份最小的合成论文 docx（标题 / 引用上标 / 数字 / 表格 / 参考文献）。"""
    doc = Document()
    doc.add_heading("1 绪论", level=1)
    p2 = doc.add_paragraph(ORIGINAL_P2)
    cite_run = p2.add_run("[1]")
    cite_run.font.superscript = True
    doc.add_paragraph(ORIGINAL_P3)
    doc.add_heading("2 方法", level=1)
    doc.add_paragraph(ORIGINAL_P5)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "模型"
    table.cell(0, 1).text = "宏F1"
    table.cell(1, 0).text = "随机森林"
    table.cell(1, 1).text = "0.9123"
    doc.add_heading("参考文献", level=1)
    doc.add_paragraph("[1] 张三. 数据挖掘方法研究[J]. 计算机学报, 2020, 43(1): 1-10.")
    doc.save(str(path))


class PipelineSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls._tmp.name)
        cls.docx = cls.work / "demo.docx"
        build_sample_docx(cls.docx)

        cls.full_md = cls.work / "full.md"
        cls.index_json = cls.work / "index.json"
        res = run_script(
            "extract_docx_text.py",
            "--input", cls.docx,
            "--output", cls.full_md,
            "--json", cls.index_json,
        )
        if res.returncode != 0:
            raise RuntimeError(f"extract failed: {res.stdout}\n{res.stderr}")

        p2 = (
            "[P2] 数据挖掘在诸多领域得到应用，但传统分析方法面对大规模数据时往往力不从心。"
            "为回应这一需求，本文尝试搭建一套可落地的分析框架，并结合已有研究展开验证。[1]"
        )
        cls.rewritten_md = cls.work / "rewritten.md"
        cls.rewritten_md.write_text(
            "\n\n".join([
                "# [P1] 1 绪论",
                p2,
                f"[P3] {ORIGINAL_P3}",
                "# [P4] 2 方法",
                "[P5] 本文对比随机森林与XGBoost两种模型，并通过五折交叉验证评估稳定性。",
                "[TABLE-6] 2行×2列（表格内容不参与改写）",
                "# [P7] 参考文献",
                "[P8] [1] 张三. 数据挖掘方法研究[J]. 计算机学报, 2020, 43(1): 1-10.",
            ]) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    # ---------- 提取 ----------
    def test_extract_docx(self):
        text = self.full_md.read_text(encoding="utf-8")
        self.assertIn("# [P1] 1 绪论", text)
        self.assertIn("[P2] " + ORIGINAL_P2 + "[1]", text)
        self.assertIn("[TABLE-6]", text)
        self.assertIn("# [P7] 参考文献", text)

        records = json.loads(self.index_json.read_text(encoding="utf-8"))
        self.assertEqual(len(records), 8)
        self.assertEqual(records[0]["type"], "heading")
        self.assertEqual(records[5]["type"], "table")
        self.assertTrue(records[5]["skip"])
        self.assertEqual(records[6]["no"], 7)

    # ---------- AIGC 预估 ----------
    def test_aigc_estimate(self):
        out_json = self.work / "aigc.json"
        res = run_script(
            "aigc_estimate.py", "--input", self.full_md, "--segments", "--json", out_json
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertGreater(data["score"], 0)
        self.assertLessEqual(data["score"], 100)
        self.assertIn("不同源", data["disclaimer"])
        self.assertTrue(data["paragraph_notes"])
        self.assertIn("段落", res.stdout + "段落")

    # ---------- 重复自查 ----------
    def test_duplication_check_with_reference(self):
        ref = self.work / "reference.txt"
        ref.write_text(
            "数据挖掘在诸多领域发挥着重要作用。传统的分析方法难以满足实际需求。",
            encoding="utf-8",
        )
        out_json = self.work / "dup.json"
        res = run_script(
            "duplication_check.py", "--input", self.full_md,
            "--ref", ref, "--json", out_json,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertGreater(data["overlap_rate_percent"], 0)
        self.assertTrue(data["ref_matches"])

    # ---------- 引用检查 ----------
    def test_citation_check_valid_and_invalid(self):
        ok_json = self.work / "cite_ok.json"
        res = run_script("citation_check.py", "--input", self.full_md, "--json", ok_json)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(ok_json.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["reference_count"], 1)
        self.assertEqual(data["cited_unique"], 1)

        bad = self.work / "bad_cite.md"
        bad.write_text(
            self.full_md.read_text(encoding="utf-8").replace("评估稳定性。", "评估稳定性[2]。"),
            encoding="utf-8",
        )
        res = run_script("citation_check.py", "--input", bad)
        self.assertEqual(res.returncode, 2)
        self.assertIn("不存在的参考文献编号", res.stdout)

    # ---------- 一致性校验 ----------
    def test_consistency_check_pass_and_fail(self):
        res = run_script(
            "consistency_check.py", "--orig", self.full_md,
            "--rewritten", self.rewritten_md, "--auto-terms",
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("全部通过", res.stdout)

        bad = self.work / "bad_rewrite.md"
        bad.write_text(
            self.rewritten_md.read_text(encoding="utf-8").replace("57444", "五万"),
            encoding="utf-8",
        )
        res = run_script(
            "consistency_check.py", "--orig", self.full_md, "--rewritten", bad
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("缺失/减少的数字", res.stdout)

    # ---------- 回写 ----------
    def test_writeback_dry_run_does_not_write(self):
        out = self.work / "dry.docx"
        res = run_script(
            "writeback_docx.py", "--docx", self.docx, "--index", self.index_json,
            "--rewritten", self.rewritten_md, "--output", out, "--dry-run",
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertFalse(out.exists())
        self.assertIn("dry-run", res.stdout)

    def test_writeback_replaces_text_and_keeps_superscript(self):
        out = self.work / "out.docx"
        res = run_script(
            "writeback_docx.py", "--docx", self.docx, "--index", self.index_json,
            "--rewritten", self.rewritten_md, "--output", out,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue(out.exists())

        doc = Document(str(out))
        texts = [p.text for p in doc.paragraphs]
        self.assertIn(REWRITTEN_P2 + "[1]", texts)
        self.assertIn(ORIGINAL_P3, texts)
        self.assertTrue(any("本文对比随机森林与XGBoost两种模型" in t for t in texts))

        p2 = next(p for p in doc.paragraphs if REWRITTEN_P2 in p.text)
        cite_runs = [r for r in p2.runs if r.text == "[1]"]
        self.assertTrue(cite_runs, "引用标记 [1] 应作为独立 run 保留")
        self.assertTrue(cite_runs[0].font.superscript, "引用标记 [1] 应保留上标格式")

        # 表格内容不被触碰
        self.assertEqual(doc.tables[0].cell(1, 1).text, "0.9123")

    def test_writeback_same_path_creates_backup(self):
        same = self.work / "same.docx"
        shutil.copy2(self.docx, same)
        res = run_script(
            "writeback_docx.py", "--docx", same, "--index", self.index_json,
            "--rewritten", self.rewritten_md, "--output", same,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        backups = list(self.work.glob("same.backup-*.docx"))
        self.assertEqual(len(backups), 1, "同路径回写前应自动备份原文档")
        self.assertIn("已自动备份", res.stdout)


if __name__ == "__main__":
    unittest.main()