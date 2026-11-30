"""生成论文侧数据模板：评价数据模板.xlsx（六张工作表）。

对应论文附录的「生成评价数据模板」脚本。旧版是一个几百行的独立脚本，
现在只保留这个入口，全部逻辑在 ``dte`` 包里。

用法::

    python scripts/01_生成评价数据模板.py            # 输出到当前目录
    python scripts/01_生成评价数据模板.py -o 结果/模板.xlsx
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _bootstrap import run

if __name__ == "__main__":
    run(["template", "--kind", "paper", "-o", "评价数据模板.xlsx"])
