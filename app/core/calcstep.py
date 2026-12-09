# -*- coding: utf-8 -*-
"""计算过程记录结构。

界面结果区与 Word 报告共用同一份 CalcStep 列表，避免两套实现。
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CalcStep:
    """一条可追溯的计算过程。"""
    sid: str                  # 公式号，如 "3-24"
    title: str                # 步骤标题
    formula: str = ""         # 公式（纯文本）
    substituted: str = ""     # 代入数值的算式
    value: Optional[float] = None
    unit: str = ""
    note: str = ""            # 口径 / 告警说明
    level: str = "info"       # info | warn | danger | ok
    block: str = ""           # 所属章节块，用于报告分组

    def as_text(self):
        parts = []
        if self.sid:
            parts.append(f"[式{self.sid}]")
        parts.append(self.title)
        out = " ".join(parts)
        if self.formula:
            out += "\n  公式：" + self.formula
        if self.substituted:
            out += "\n  代入：" + self.substituted
        if self.value is not None:
            out += f"\n  结果：{self.value} {self.unit}".rstrip()
        if self.note:
            out += "\n  说明：" + self.note
        return out


class CalcLog:
    """按顺序记录计算步骤。"""

    def __init__(self):
        self.steps = []

    def add(self, sid, title, formula="", substituted="", value=None,
            unit="", note="", level="info", block=""):
        st = CalcStep(sid, title, formula, substituted, value, unit, note, level, block)
        self.steps.append(st)
        return st

    def of_block(self, block):
        return [s for s in self.steps if s.block == block]

    def __iter__(self):
        return iter(self.steps)

    def __len__(self):
        return len(self.steps)
