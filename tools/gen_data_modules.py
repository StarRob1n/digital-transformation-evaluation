"""由 legacy_snapshot.json 生成 src/dte/indicators.py 与 src/dte/dataset.py。

生成物是静态 Python 常量（不用 json 运行期加载），方便在 GitHub 上直接阅读与 review。

用法（仓库根目录）：
    python tools/gen_data_modules.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parents[1]
SNAPSHOT = REPO / "tools/legacy_snapshot.json"
SRC = REPO / "src/dte"

HEADER = '''"""{title}。

{note}
"""
from __future__ import annotations

from dataclasses import dataclass

'''

INDICATORS_HEAD = HEADER.format(
    title="指标体系：4 个维度、36 项指标、5 级阶段阈值与维度权重调节系数",
    note=(
        "数值与论文《制造业企业数字化转型评价方法研究》附录 A 完全一致，\n"
        "来源见 tools/legacy_snapshot.json 与 tools/extract_legacy_snapshot.py。"
    ),
)


def fmt_str(value: str) -> str:
    if '"' in value or "\\" in value:
        raise ValueError(f"需要转义的字符串: {value!r}")
    return f'"{value}"'


def gen_indicators(snap: dict[str, Any]) -> str:
    dims = snap["维度"]
    lines = [
        INDICATORS_HEAD,
        "#: 四个一级维度，顺序与论文一致，也决定综合得分明细列的顺序",
        f'DIMENSIONS: tuple[str, ...] = ({", ".join(fmt_str(d) for d in dims)})',
        "",
        "#: 阶段编号 -> 阶段名称",
        "STAGE_NAMES: dict[int, str] = {",
    ]
    for code in sorted(snap["阶段名称"], key=int):
        lines.append(f'    {code}: {fmt_str(snap["阶段名称"][code])},')
    lines += ["}", "", "", "@dataclass(frozen=True, slots=True)", "class Indicator:", '    """一项评价指标。"""', ""]
    for field, typ, doc in (
        ("no", "int", "1 起的序号"),
        ("name", "str", "指标名称，如 设备联网率(%)"),
        ("dimension", "str", "一级维度"),
        ("sub_dimension", "str", "二级维度（论文模板写法 A1基础设施）"),
        ("form_sub_dimension", "str", "二级维度（企业填报表写法 A1 基础设施）"),
        ("direction", "str", "指标方向：正向 / 负向"),
        ("unit", "str", "量纲，如 % 或 分"),
        ("lower", "int", "标准化下界"),
        ("lower_source", "str", "下界取值依据"),
        ("upper", "int", "标准化上界"),
        ("upper_source", "str", "上界取值依据"),
        ("is_threshold", "bool", "是否为关键门槛指标（决定阶段判定）"),
        ("meaning", "str", "指标含义，用于企业填报表"),
        ("suggested_source", "str", "建议数据来源，用于企业填报表"),
    ):
        lines.append(f"    {field}: {typ}")
        lines.append(f'    """{doc}"""')
    lines += [
        "",
        "    @property",
        "    def index(self) -> int:",
        '        """0 起的列下标。"""',
        "        return self.no - 1",
        "",
        "",
        "#: 36 项指标，顺序即打分矩阵的列顺序",
        "INDICATORS: tuple[Indicator, ...] = (",
    ]
    for ind in snap["指标"]:
        lines += [
            "    Indicator(",
            f'        no={ind["序号"]},',
            f'        name={fmt_str(ind["指标名称"])},',
            f'        dimension={fmt_str(ind["一级维度"])},',
            f'        sub_dimension={fmt_str(ind["二级维度"])},',
            f'        form_sub_dimension={fmt_str(ind["二级维度_表单"])},',
            f'        direction={fmt_str(ind["方向"])},',
            f'        unit={fmt_str(ind["量纲"])},',
            f'        lower={ind["下界"]},',
            f'        lower_source={fmt_str(ind["下界来源"])},',
            f'        upper={ind["上界"]},',
            f'        upper_source={fmt_str(ind["上界来源"])},',
            f'        is_threshold={ind["门槛指标"]},',
            f'        meaning={fmt_str(ind["指标含义"])},',
            f'        suggested_source={fmt_str(ind["建议数据来源"])},',
            "    ),",
        ]
    lines += [")", "", "", "#: 门槛指标名称（5 项），阶段判定只看这几列", "THRESHOLD_INDICATORS: tuple[str, ...] = tuple("]
    lines.append("    ind.name for ind in INDICATORS if ind.is_threshold")
    lines += [")", "", "#: 阶段 -> {门槛指标名称: 阈值}；未列出的阶段（L1）表示无门槛要求", "STAGE_THRESHOLDS: dict[int, dict[str, int]] = {"]
    for code in sorted(snap["阶段阈值"], key=int):
        lines.append(f"    {code}: {{")
        for name, val in snap["阶段阈值"][code].items():
            lines.append(f"        {fmt_str(name)}: {val},")
        lines.append("    },")
    lines += ["}", "", "", "#: 阶段 -> {维度: 权重调节系数}；每个阶段四个系数之和恒为 0", "WEIGHT_ADJUSTMENTS: dict[int, dict[str, float]] = {"]
    for code in sorted(snap["权重调节"], key=int):
        parts = ", ".join(f"{fmt_str(d)}: {v}" for d, v in snap["权重调节"][code].items())
        lines.append(f"    {code}: {{{parts}}},")
    lines += ["}", ""]
    return "\n".join(lines)


DATASET_HEAD = HEADER.format(
    title="内置数据：6 家参考企业、3 家案例企业、数据来源溯源",
    note=(
        "参考企业 R1–R6 覆盖 L1–L5，为熵权法提供稳定基准；案例企业 A/B/C 用于论文验证。\n"
        "溯源信息由 (企业, 维度) 的默认依据 + 少量指标级例外组成，见 PROVENANCE。"
    ),
)


def gen_dataset(snap: dict[str, Any]) -> str:
    sample = snap["示例填报"]
    lines = [DATASET_HEAD, "", "@dataclass(frozen=True, slots=True)", "class Enterprise:", '    """一家企业的一行原始数据。"""', ""]
    for field, typ, doc in (
        ("code", "str", "企业编号，如 R1 / A"),
        ("name", "str", "企业名称"),
        ("stage", "int", "对应阶段编号 1–5"),
        ("industry", "str", "对应行业"),
        ("weak_dimension", "str | None", "手工标注的短板维度，仅案例企业有"),
        ("values", "tuple[float, ...]", "36 项指标原始取值，顺序同 INDICATORS"),
    ):
        lines.append(f"    {field}: {typ}")
        lines.append(f'    """{doc}"""')
    lines += ["", "    @property", "    def column_count(self) -> int:", '        """指标个数。"""', "        return len(self.values)", "", ""]

    def emit(companies: list[dict[str, Any]], const_name: str, doc: str) -> list[str]:
        out = [f"#: {doc}", f"{const_name}: tuple[Enterprise, ...] = ("]
        for c in companies:
            vals = ", ".join(str(v) for v in c["values"])
            out += [
                "    Enterprise(",
                f'        code={fmt_str(c["企业编号"])},',
                f'        name={fmt_str(c["企业名称"])},',
                f'        stage={int(c["对应阶段"][1])},',
                f'        industry={fmt_str(c["对应行业"])},',
                f'        weak_dimension={fmt_str(c["短板维度"]) if c.get("短板维度") else "None"},',
                f"        values=({vals}),",
                "    ),",
            ]
        out.append(")")
        return out

    lines += emit(snap["参考企业"], "REFERENCE_ENTERPRISES", "6 家参考企业，覆盖 L1–L5")
    lines += [""]
    lines += emit(snap["案例企业"], "CASE_ENTERPRISES", "3 家案例企业（论文第 5 章验证对象）")
    lines += ["", "", "#: 企业编号 -> {维度: (推算依据, 参考文献)}", "PROVENANCE: dict[str, dict[str, tuple[str, str]]] = {"]
    for cid, item in snap["追踪溯源"].items():
        lines.append(f"    {fmt_str(cid)}: {{")
        for dim, (narrative, ref) in item["默认"].items():
            lines.append(f"        {fmt_str(dim)}: ({fmt_str(narrative)}, {fmt_str(ref)}),")
        lines.append("    },")
    lines += ["}", "", "#: 企业编号 -> {指标下标(0 起): (推算依据, 参考文献)}，覆盖维度级默认值", "PROVENANCE_OVERRIDES: dict[str, dict[int, tuple[str, str]]] = {"]
    for cid, item in snap["追踪溯源"].items():
        if not item["例外"]:
            continue
        lines.append(f"    {fmt_str(cid)}: {{")
        for idx, (narrative, ref) in sorted(item["例外"].items(), key=lambda kv: int(kv[0])):
            lines.append(f"        {int(idx)}: ({fmt_str(narrative)}, {fmt_str(ref)}),")
        lines.append("    },")
    lines += [
        "}",
        "",
        "",
        "def provenance_of(code: str, index: int) -> tuple[str, str]:",
        '    """取某企业某项指标的 (推算依据, 参考文献)；缺省按维度回退。"""',
        "    override = PROVENANCE_OVERRIDES.get(code, {}).get(index)",
        "    if override is not None:",
        "        return override",
        "    from .indicators import DIMENSIONS, INDICATORS",
        "",
        "    dimension = INDICATORS[index].dimension",
        "    table = PROVENANCE.get(code, {})",
        "    if dimension in table:",
        "        return table[dimension]",
        "    return (f\"{dimension}按行业均值推算\", \"GB/T 39116\")",
        "",
        "",
        "def all_enterprises() -> tuple[Enterprise, ...]:",
        '    """参考企业 + 案例企业，即打分矩阵的行顺序。"""',
        "    return REFERENCE_ENTERPRISES + CASE_ENTERPRISES",
        "",
        "",
        "#: 示例填报用的企业名（旧验证模板里那份样例数据的企业）",
        f'SAMPLE_FORM_NAME = "{sample["名称"]}"',
        "",
        "#: 示例填报用的 36 项指标值，供 `dte template --kind enterprise --sample` 预填表单",
        "SAMPLE_FORM_VALUES: tuple[float, ...] = (",
        *[
            "    " + ", ".join(str(v) for v in values) + ","
            for values in [sample["指标值"][i : i + 6] for i in range(0, len(sample["指标值"]), 6)]
        ],
        ")",
        "",
    ]
    # DIMENSIONS 在函数里用到，保证导入顺序无关
    return "\n".join(lines).replace("    from .indicators import DIMENSIONS, INDICATORS\n\n", "    from .indicators import INDICATORS\n\n")


def _tidy(text: str) -> str:
    """压掉多余空行并保证文件以单个换行结尾，让生成结果一次就符合 ruff。"""
    text = re.sub(r"\n{3,}", "\n\n\n", text)
    # 导入块之后：紧跟注释/常量时 ruff 只允许一个空行，紧跟 class/def 时要求两个
    text = re.sub(
        r"(from dataclasses import dataclass\n)\n+(?=#)", r"\1\n", text, count=1
    )
    return text.rstrip("\n") + "\n"


def main() -> None:
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    SRC.mkdir(parents=True, exist_ok=True)
    ind_path = SRC / "indicators.py"
    data_path = SRC / "dataset.py"
    ind_path.write_text(_tidy(gen_indicators(snap)), encoding="utf-8", newline="\n")
    data_path.write_text(_tidy(gen_dataset(snap)), encoding="utf-8", newline="\n")
    print(f"已写出 {ind_path.relative_to(REPO)}（{len(ind_path.read_text(encoding='utf-8'))} 字符）")
    print(f"已写出 {data_path.relative_to(REPO)}（{len(data_path.read_text(encoding='utf-8'))} 字符）")


if __name__ == "__main__":
    main()
