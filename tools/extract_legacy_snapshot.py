"""把旧论文脚本里的数据一次性抽成 JSON 快照（作为新仓库的数据来源与审计凭据）。

用法（在仓库根目录执行）：
    python tools/extract_legacy_snapshot.py

默认从同一工作区的 02_代码/论文原版/ 读取旧脚本（论文附录里的脚本副本），
可用环境变量 DTE_LEGACY_ROOT 指向别的目录。

输入：
    论文原版/01_论文模型代码/01_生成评价数据模板.py
    论文原版/02_企业自行验证/01_生成空白填报表单.py
    论文原版/02_企业自行验证/企业验证数据模板.xlsx       （示例填报值）
    论文原版/02_企业自行验证/01_生成空白填报表单.py       （"填写说明"正文）
输出：
    tools/legacy_snapshot.json
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO.parent
LEGACY = Path(os.environ.get("DTE_LEGACY_ROOT") or REPO.parent / "论文原版")
PAPER_GEN = LEGACY / "01_论文模型代码/01_生成评价数据模板.py"
ENT_GEN = LEGACY / "02_企业自行验证/01_生成空白填报表单.py"
ENT_XLSX = LEGACY / "02_企业自行验证/企业验证数据模板.xlsx"
ENT_FILLED = ENT_XLSX
OUT = REPO / "tools/legacy_snapshot.json"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def split_value(text: str) -> str:
    """把 'L5引领级，设备全面互联；取值95' 里的 '；取值95' 去掉。"""
    return re.sub(r"；取值.*$", "", text)


def dedupe_provenance(templates: dict[str, Any], dims: list[str]) -> dict[str, Any]:
    """(企业, 维度) 多数表决出默认依据，其余记为指标级例外。"""
    result: dict[str, Any] = {}
    for cid, tpl in templates.items():
        buckets: dict[str, list[tuple[int, str, str]]] = {}
        for i, (text, ref) in enumerate(tpl["data"]):
            buckets.setdefault(dims[i], []).append((i, split_value(text), ref))
        default: dict[str, list[str]] = {}
        overrides: dict[str, list[str]] = {}
        for dim, rows in buckets.items():
            counts = Counter((n, r) for _, n, r in rows)
            (best_n, best_r), _ = counts.most_common(1)[0]
            default[dim] = [best_n, best_r]
            for i, n, r in rows:
                if (n, r) != (best_n, best_r):
                    overrides[str(i)] = [n, r]
        result[cid] = {"名称": tpl["企业名称"], "默认": default, "例外": overrides}
    return result


def main() -> None:
    paper = load_module(PAPER_GEN, "legacy_paper_gen")
    ent = load_module(ENT_GEN, "legacy_ent_gen")

    dims = [ind["一级维度"] for ind in paper.INDICATORS]
    company_dims = [ind["一级维度"] for ind in paper.INDICATORS]

    # THRESHOLDS / ADJUSTMENTS 在旧脚本里是 DataFrame（整表读入），这里转成按阶段索引的字典
    threshold_cols = [c for c in paper.THRESHOLDS.columns if c not in ("阶段", "阶段名称")]
    stage_thresholds: dict[str, dict[str, int]] = {}
    for _, row in paper.THRESHOLDS.iterrows():
        stage_thresholds[str(int(row["阶段"]))] = {
            c: int(row[c]) for c in threshold_cols
        }

    stage_names: dict[str, str] = {}
    for _, row in paper.ADJUSTMENTS.iterrows():
        stage_names[str(int(row["阶段"]))] = str(row["阶段名称"])

    weight_adjust: dict[str, dict[str, float]] = {}
    for _, row in paper.ADJUSTMENTS.iterrows():
        weight_adjust[str(int(row["阶段"]))] = {
            d: float(row[d]) for d in paper.ADJUSTMENTS.columns
            if d not in ("阶段", "阶段名称", "系数之和")
        }

    # 企业版表单里的 二级维度 写成 "A1 基础设施"，论文版写成 "A1基础设施"，两边都留
    form_by_no = {row["序号"]: row for row in ent.INDICATORS_FORM}
    indicators = []
    for ind in paper.INDICATORS:
        no = ind["序号"]
        form = form_by_no[no]
        indicators.append(
            {
                "序号": no,
                "指标名称": ind["指标名称"],
                "一级维度": ind["一级维度"],
                "二级维度": ind["二级维度"],
                "二级维度_表单": form["二级维度"],
                "方向": ind["方向"],
                "量纲": ind["量纲"],
                "下界": ind["下界"],
                "下界来源": ind["下界来源"],
                "上界": ind["上界"],
                "上界来源": ind["上界来源"],
                "门槛指标": bool(ind["是否门槛指标"] == "是"),
                "指标含义": form["指标含义"],
                "建议数据来源": form["建议数据来源"],
            }
        )

    instructions = pd.read_excel(ENT_XLSX, sheet_name="填写说明").values.tolist()

    # 旧的企业验证模板出厂即带一家示例企业填好的 36 项数值，抽出来作为 --sample 的数据源
    filled = pd.read_excel(ENT_FILLED, sheet_name="指标填写表")
    sample_values = [int(v) for v in filled["填写值"].tolist()]
    if len(sample_values) != len(indicators):
        raise SystemExit(f"示例填报值个数不对：{len(sample_values)}")

    snapshot = {
        "说明": "由旧论文脚本一次性抽取，仅作数据来源留档；运行时不再依赖本文件。",
        "维度": list(dict.fromkeys(company_dims)),
        "阶段名称": stage_names,
        "指标": indicators,
        "参考企业": paper.REF_COMPANIES,
        "案例企业": paper.CASE_COMPANIES,
        "阶段阈值": stage_thresholds,
        "权重调节": weight_adjust,
        "追踪溯源": dedupe_provenance(paper.TRACKING_TEMPLATES, dims),
        "追踪原始": {
            cid: tpl["data"] for cid, tpl in paper.TRACKING_TEMPLATES.items()
        },
        "填写说明": instructions,
        "示例填报": {"名称": "外部验证企业", "指标值": sample_values},
    }

    OUT.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )

    n_pairs = sum(len(v["默认"]) for v in snapshot["追踪溯源"].values())
    n_over = sum(len(v["例外"]) for v in snapshot["追踪溯源"].values())
    print(f"已写出 {OUT.relative_to(REPO)}")
    print(f"  指标 {len(indicators)} 项，维度 {snapshot['维度']}")
    print(f"  参考企业 {len(snapshot['参考企业'])}，案例企业 {len(snapshot['案例企业'])}")
    print(f"  溯源：默认维度条目 {n_pairs}，指标级例外 {n_over}")
    print(f"  填写说明 {len(instructions)} 条")
    print(f"  示例填报 {len(sample_values)} 项（来自旧企业验证模板）")


if __name__ == "__main__":
    main()
