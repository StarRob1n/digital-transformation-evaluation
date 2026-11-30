"""生成企业侧空白填报表单：企业验证数据模板.xlsx（五张工作表）。

对应论文附录「企业自行验证」里的第一个脚本。表单已内置参考企业与权重参数，
企业只需填写「指标填写表」的 K 列。

用法::

    python scripts/enterprise/01_生成空白填报表单.py
    python scripts/enterprise/01_生成空白填报表单.py -o 自定义.xlsx
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _bootstrap import run

if __name__ == "__main__":
    run(["template", "--kind", "enterprise", "-o", "企业验证数据模板.xlsx"])
