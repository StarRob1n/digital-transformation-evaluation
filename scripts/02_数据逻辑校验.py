"""数据逻辑校验：按 C1–C9 检查指标之间的业务约束。

对应论文附录的「数据逻辑校验」脚本。默认校验内置的 9 家企业（6 家参考 +
3 家案例），也可以用 ``--data`` 指定论文侧模板、用 ``--enterprise`` 校验
企业填报的数据。

用法::

    python scripts/02_数据逻辑校验.py
    python scripts/02_数据逻辑校验.py --data 评价数据模板.xlsx
    python scripts/02_数据逻辑校验.py --enterprise 企业验证数据模板.xlsx
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _bootstrap import run

if __name__ == "__main__":
    run(["validate"])
