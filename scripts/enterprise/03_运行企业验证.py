"""企业自评端到端：读取填报数据 → 注入模型 → 输出验证结果.xlsx。

对应论文附录「企业自行验证」里的主脚本。旧版用 tkinter 弹窗询问企业名称，
在服务器或 CI 上没法跑；现在改成命令行参数，默认值保持与旧版一致。

用法::

    python scripts/enterprise/03_运行企业验证.py
    python scripts/enterprise/03_运行企业验证.py --name 某某制造 --industry 汽车零部件
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _bootstrap import run

if __name__ == "__main__":
    run(["verify", "--enterprise", "企业验证数据模板.xlsx", "-o", "验证结果.xlsx"])
