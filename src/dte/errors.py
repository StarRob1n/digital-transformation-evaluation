"""异常类型：所有对外报错都从这里派生，便于调用方精确捕获。"""

from __future__ import annotations


class DteError(Exception):
    """本项目所有异常的基类。"""


class DataError(DteError):
    """输入数据不满足模型要求（缺列、长度不对、数值非法等）。"""


class TemplateError(DteError):
    """模板文件缺失或结构不符合约定。"""


class UsageError(DteError):
    """命令行参数组合不合法。"""
