"""主模型：熵权 + 阶段动态权重 + TOPSIS + 三方案对比 + 敏感性分析。

对应论文附录的「评价模型」脚本，输出 ``模型结果.xlsx``（四张表）。
旧版脚本里的算法已完整移植到 ``dte.model`` / ``dte.comparison`` /
``dte.sensitivity``，并有单元测试与 golden 数值守护。

用法::

    python scripts/03_评价模型.py
    python scripts/03_评价模型.py -o 结果/模型结果.xlsx --json 结果/results.json
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _bootstrap import run

if __name__ == "__main__":
    run(["evaluate", "-o", "模型结果.xlsx"])
