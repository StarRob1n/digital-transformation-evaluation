"""企业填报后的数据逻辑校验（C1–C9）。

对应论文附录「企业自行验证」里的第二个脚本。因为表单里的参考企业数据是
现成的，这里默认校验参考企业，避免企业还没填完就被报「有指标没填」；
填完之后用 ``--enterprise`` 校核自己的数据更直接。

用法::

    python scripts/enterprise/02_数据逻辑校验.py
    python scripts/enterprise/02_数据逻辑校验.py --enterprise 企业验证数据模板.xlsx
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _bootstrap import run

if __name__ == "__main__":
    run(["validate"])
