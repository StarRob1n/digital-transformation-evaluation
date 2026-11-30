"""旧脚本的公共引导：把 ``src`` 挂进 ``sys.path``，统一 UTF-8 输出。

论文附录里的六个脚本各保留一个同名入口，方便答辩时按附录重现；真正的逻辑
都在 ``dte`` 包里，这里只负责「找到包 + 转调命令行」。
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path


def run(args: Sequence[str]) -> None:
    """以 ``args`` 调用 ``dte.cli.main``；命令行追加的参数会覆盖默认输出路径。"""
    root = Path(__file__).resolve().parents[1]
    src = root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

    from dte.cli import main

    raise SystemExit(main([*args, *sys.argv[1:]]))
