"""对比新旧输出：逐表逐格检查是否与旧版产物一致。

用法::

    python tools/compare_golden.py                       # 模型结果
    python tools/compare_golden.py 旧.xlsx 新.xlsx       # 任意两个工作簿
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd

LEGACY = Path(os.environ.get("DTE_LEGACY_RESULT") or Path(__file__).resolve().parents[1] / "../论文原版/01_论文模型代码/模型结果.xlsx")
NEW = Path("结果/模型结果.xlsx")


def main(argv: list[str]) -> int:
    legacy_path, new_path = (Path(argv[0]), Path(argv[1])) if len(argv) >= 2 else (LEGACY, NEW)
    ok = True
    legacy = pd.ExcelFile(legacy_path)
    new = pd.ExcelFile(new_path)

    print("旧表:", legacy.sheet_names)
    print("新表:", new.sheet_names)
    if legacy.sheet_names != new.sheet_names:
        print("!! 工作表不一致")
        ok = False

    for name in legacy.sheet_names:
        if name not in new.sheet_names:
            continue
        left = pd.read_excel(legacy_path, sheet_name=name)
        right = pd.read_excel(new_path, sheet_name=name)
        same_cols = list(left.columns) == list(right.columns)
        print(f"\n=== {name} | 列一致={same_cols} | 形状 {left.shape} vs {right.shape}")
        if not same_cols:
            print("  旧列:", list(left.columns))
            print("  新列:", list(right.columns))
            ok = False
            continue
        if left.shape != right.shape:
            ok = False
        # 逐列比较，容忍 1e-6 的浮点差
        for col in left.columns:
            a, b = left[col], right[col]
            if a.dtype.kind in "fi" and b.dtype.kind in "fi":
                diff = (a.astype(float) - b.astype(float)).abs().max()
                if diff > 1e-6:
                    print(f"  !! 列 {col} 最大差异 {diff}")
                    print(a.compare(b) if hasattr(a, "compare") else "")
                    ok = False
            else:
                # 数值型文本（如 95 与 95.0）按数值比，其余按字符串比
                af = pd.to_numeric(a, errors="coerce")
                bf = pd.to_numeric(b, errors="coerce")
                both = af.notna() & bf.notna()
                num_bad = both & ((af - bf).abs() > 1e-6)
                text_bad = ~both & (a.astype(str).fillna("") != b.astype(str).fillna(""))
                mismatch = num_bad | text_bad
                if mismatch.any():
                    print(f"  !! 列 {col} 有 {int(mismatch.sum())} 处不同")
                    idx = mismatch[mismatch].index[:5]
                    for i in idx:
                        print(f"     第{i}行: {a.iloc[i]!r} vs {b.iloc[i]!r}")
                    ok = False
    print("\n结论:", "完全一致 ✓" if ok else "存在差异 ✗")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
