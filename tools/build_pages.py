"""把评价结果渲染成一个静态页，供 GitHub Pages 展示。

不引入模板引擎：页面只有几张表，用 f-string 拼 HTML 比装一个 Jinja 更省事。
生成的文件可以直接用浏览器打开，也可以挂到 Pages 上。

用法::

    python tools/build_pages.py --outdir _site
"""

from __future__ import annotations

import argparse
import html
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dte import DIMENSIONS, EvaluationData, evaluate, write_results, write_workbook  # noqa: E402
from dte.comparison import flat_rows  # noqa: E402
from dte.sensitivity import analyze_all  # noqa: E402
from dte.tables import (  # noqa: E402
    SHEET_ADJUSTMENTS,
    SHEET_CASES,
    SHEET_INDICATORS,
    SHEET_REFERENCE,
    SHEET_THRESHOLDS,
    SHEET_TRACKING,
    adjustment_table,
    indicator_rows,
    matrix_rows,
    summary_rows,
    threshold_table,
    tracking_rows,
    weight_rows,
)

REPO = "https://github.com/StarRob1n/digital-transformation-evaluation"

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 48px 20px 72px;
  font: 15px/1.65 -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
  color: #1c2430; background: #f6f7f9;
}
main { max-width: 1080px; margin: 0 auto; }
h1 { font-size: 26px; margin: 0 0 6px; letter-spacing: .3px; }
h2 { font-size: 17px; margin: 40px 0 12px; padding-bottom: 6px; border-bottom: 1px solid #e2e6ec; }
p.lead { color: #55627a; margin: 0 0 28px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }
.card { background: #fff; border: 1px solid #e2e6ec; border-radius: 10px; padding: 16px 18px; }
.card h3 { margin: 0 0 4px; font-size: 14px; font-weight: 600; color: #55627a; }
.card .score { font-size: 34px; font-weight: 650; letter-spacing: -.5px; }
.card .meta { color: #55627a; font-size: 13px; margin-top: 6px; }
.badge { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 12px; background: #eef2ff; color: #334bb5; }
table { width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e2e6ec; border-radius: 10px; overflow: hidden; font-size: 14px; }
th, td { padding: 9px 12px; text-align: left; border-bottom: 1px solid #eef1f5; }
th { background: #f0f3f8; font-weight: 600; color: #33415c; font-size: 13px; }
tbody tr:last-child td { border-bottom: none; }
td.num { font-variant-numeric: tabular-nums; }
footer { margin-top: 48px; color: #7a869c; font-size: 13px; }
a { color: #2f5bd0; }
code { background: #eef1f5; padding: 1px 5px; border-radius: 4px; font-size: 13px; }
"""

NUMERIC = {"综合得分", "动态权重", "基准得分", "均值", "标准差", "区间宽度", *DIMENSIONS}


def _text(value: object) -> str:
    """数字按人类习惯显示：整数不带小数点，其余保留两位。"""
    if isinstance(value, bool):
        return html.escape(str(value))
    if isinstance(value, (int, float)):
        if float(value) == int(value):
            return str(int(value))
        return f"{float(value):.2f}"
    return html.escape(str(value))


def _table(columns: list[str], rows: list[dict[str, object]]) -> str:
    head = "".join(f"<th>{html.escape(name)}</th>" for name in columns)
    body = []
    for row in rows:
        cells = []
        for name in columns:
            cls = ' class="num"' if name in NUMERIC else ""
            cells.append(f"<td{cls}>{_text(row.get(name, ''))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        "<table><thead><tr>"
        + head
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def _cards(summary: list[dict[str, object]]) -> str:
    cards = []
    for row in summary:
        company = html.escape(str(row["企业"]))
        score = _text(row["综合得分"])
        stage = html.escape(str(row["转型阶段"]))
        strong = html.escape(str(row["优势维度"]))
        weak = html.escape(str(row["短板维度"]))
        cards.append(
            '<article class="card">'
            f"<h3>{company}</h3>"
            f'<div class="score">{score}</div>'
            f'<div class="meta"><span class="badge">{stage}</span>'
            f" · 优势 {strong} · 短板 {weak}</div>"
            "</article>"
        )
    return "".join(cards)


def build(outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    data = EvaluationData()
    result = evaluate(data)
    reports = analyze_all(result)

    summary = summary_rows(result)
    weights = weight_rows(result)
    comparison = flat_rows(result)
    sensitivity = [report.as_row() for report in reports]

    write_results(outdir / "模型结果.xlsx", result, reports)
    write_workbook(
        outdir / "评价数据模板.xlsx",
        {
            SHEET_INDICATORS: indicator_rows(data.indicators),
            SHEET_REFERENCE: matrix_rows(data.reference),
            SHEET_CASES: matrix_rows(data.cases, include_weak=True),
            SHEET_THRESHOLDS: threshold_table(data),
            SHEET_ADJUSTMENTS: adjustment_table(data),
            SHEET_TRACKING: tracking_rows(data),
        },
    )

    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>制造业企业数字化转型评价 · 结果页</title>
<style>{CSS}</style>
</head>
<body>
<main>
  <h1>制造业企业数字化转型评价</h1>
  <p class="lead">改进熵权—TOPSIS 动态评价模型 · 本科毕业论文配套实现 ·
     本页由 <code>tools/build_pages.py</code> 自动生成，数据与论文附录一致。</p>

  <h2>评价结果</h2>
  <div class="cards">{_cards(summary)}</div>

  <h2>四维得分、权重与短板</h2>
  {_table(list(summary[0].keys()), summary)}

  <h2>维度权重（熵权 × 阶段调节）</h2>
  {_table(["企业", "维度", "动态权重"], weights)}

  <h2>三方案对比</h2>
  {_table(list(comparison[0].keys()), comparison)}

  <h2>敏感性分析（Top5 单点扰动 + 500 次组合扰动）</h2>
  {_table(list(sensitivity[0].keys()), sensitivity)}

  <h2>下载</h2>
  <ul>
    <li><a href="模型结果.xlsx">模型结果.xlsx</a>（四张结果表）</li>
    <li><a href="评价数据模板.xlsx">评价数据模板.xlsx</a>（六张数据表）</li>
  </ul>

  <footer>
    生成于 {date.today().isoformat()} ·
    <a href="{REPO}">GitHub 仓库</a> ·
    <a href="{REPO}#readme">方法说明</a>
  </footer>
</main>
</body>
</html>
"""
    index = outdir / "index.html"
    index.write_text(page, encoding="utf-8")
    return index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成静态结果页")
    parser.add_argument("--outdir", default="_site")
    args = parser.parse_args(argv)
    index = build(Path(args.outdir))
    print(f"静态页已生成：{index.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
