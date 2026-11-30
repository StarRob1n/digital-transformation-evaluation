"""命令行端到端测试：六个旧脚本对应的子命令都要能跑通。"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from dte.cli import main


def test_template_paper(tmp_path: Path, capsys):
    target = tmp_path / "评价数据模板.xlsx"
    assert main(["template", "--kind", "paper", "-o", str(target)]) == 0
    assert target.exists()
    book = pd.ExcelFile(target)
    assert len(book.sheet_names) == 6
    out = capsys.readouterr().out
    assert "6 张工作表" in out


def test_template_enterprise(tmp_path: Path):
    target = tmp_path / "企业验证数据模板.xlsx"
    assert main(["template", "--kind", "enterprise", "-o", str(target)]) == 0
    assert len(pd.ExcelFile(target).sheet_names) == 5


def test_validate_builtin_data(capsys):
    assert main(["validate"]) == 0
    out = capsys.readouterr().out
    assert "全部逻辑约束通过" in out


def test_validate_strict_returns_one_on_violation(tmp_path: Path):
    from dte import CASE_ENTERPRISES, write_workbook
    from dte.tables import SHEET_FORM, form_rows

    path = tmp_path / "坏数据.xlsx"
    values = list(CASE_ENTERPRISES[0].values)
    values[0] = 1.0  # 设备联网率 1%，必然触发 C1
    write_workbook(path, {SHEET_FORM: form_rows(values=values)})
    assert main(["validate", "--enterprise", str(path)]) == 0
    assert main(["validate", "--enterprise", str(path), "--strict"]) == 1


def test_evaluate_writes_workbook_and_json(tmp_path: Path):
    workbook = tmp_path / "模型结果.xlsx"
    payload = tmp_path / "results.json"
    code = main(
        [
            "evaluate",
            "-o",
            str(workbook),
            "--json",
            str(payload),
            "--no-sensitivity",
        ]
    )
    assert code == 0
    assert workbook.exists()
    data = json.loads(payload.read_text(encoding="utf-8"))
    assert data["version"]
    companies = {item["code"]: item for item in data["companies"]}
    assert companies["A"]["score"] == pytest.approx(58.13)
    assert companies["A"]["stage"] == 4
    assert companies["A"]["stage_name"] == "L4 优化级"
    assert companies["B"]["score"] == pytest.approx(32.97)
    assert companies["C"]["score"] == pytest.approx(9.78)
    assert data["sensitivity"] == []


def test_evaluate_missing_template_returns_two(tmp_path: Path, capsys):
    assert main(["evaluate", "--data", str(tmp_path / "不存在.xlsx")]) == 2
    assert "错误" in capsys.readouterr().err


def test_verify_injects_enterprise(tmp_path: Path):
    from dte import CASE_ENTERPRISES, REFERENCE_ENTERPRISES, write_workbook
    from dte.tables import (
        SHEET_FORM,
        SHEET_FORM_ADJUSTMENTS,
        SHEET_FORM_THRESHOLDS,
        SHEET_INSTRUCTIONS,
        SHEET_REF_DATA,
        adjustment_table,
        form_rows,
        instruction_rows,
        matrix_rows,
        threshold_table,
    )

    form = tmp_path / "企业验证数据模板.xlsx"
    write_workbook(
        form,
        {
            SHEET_FORM: form_rows(values=list(CASE_ENTERPRISES[1].values)),
            SHEET_INSTRUCTIONS: instruction_rows(),
            SHEET_REF_DATA: matrix_rows(REFERENCE_ENTERPRISES),
            SHEET_FORM_THRESHOLDS: threshold_table(),
            SHEET_FORM_ADJUSTMENTS: adjustment_table(),
        },
    )
    out = tmp_path / "验证结果.xlsx"
    assert main(["verify", "--enterprise", str(form), "--name", "外部企业X", "-o", str(out)]) == 0
    frame = pd.read_excel(out, sheet_name="评价结果汇总")
    assert len(frame) == 4
    assert frame["企业"].str.endswith("外部企业X").sum() == 1


def test_reproduce_outputs_all_artifacts(tmp_path: Path):
    outdir = tmp_path / "结果"
    assert main(["reproduce", "--outdir", str(outdir)]) == 0
    names = {path.name for path in outdir.iterdir()}
    assert {
        "评价数据模板.xlsx",
        "企业验证数据模板.xlsx",
        "模型结果.xlsx",
        "results.json",
        "results.md",
    } <= names
    assert "企业A" in (outdir / "results.md").read_text(encoding="utf-8")


def test_reproduce_without_sensitivity(tmp_path: Path):
    outdir = tmp_path / "结果"
    assert main(["reproduce", "--outdir", str(outdir), "--no-sensitivity"]) == 0
    assert "敏感性分析" not in pd.ExcelFile(outdir / "模型结果.xlsx").sheet_names


def test_unknown_command_exits_2():
    with pytest.raises(SystemExit) as excinfo:
        main(["nope"])
    assert excinfo.value.code == 2
