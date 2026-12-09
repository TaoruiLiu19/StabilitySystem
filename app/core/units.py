# -*- coding: utf-8 -*-
"""单位换算工具。

约定：内核一律使用 SI（m / kg / N / Pa / rad），界面与报告使用工程单位
（mm / t / kN / MPa / L / 度 / %）。所有换算只允许在边界处进行一次。
"""
import math

# ---------- 长度 ----------
mm2m = lambda v: v / 1000.0
m2mm = lambda v: v * 1000.0

# ---------- 质量 ----------
t2kg = lambda v: v * 1000.0
kg2t = lambda v: v / 1000.0

# ---------- 力 ----------
kN2N = lambda v: v * 1000.0
N2kN = lambda v: v / 1000.0

# ---------- 压力 ----------
MPa2Pa = lambda v: v * 1.0e6
Pa2MPa = lambda v: v / 1.0e6

# ---------- 容积 ----------
L2m3 = lambda v: v / 1000.0

# ---------- 角度 ----------
def deg2rad(v):
    return math.radians(v)


def rad2deg(v):
    return math.degrees(v)


# ---------- 坡度 ----------
def pct2tan(pct):
    """坡度百分数 -> tan 值。如 5% -> 0.05"""
    return pct / 100.0


def tan2pct(t):
    """tan 值 -> 坡度百分数。如 0.05 -> 5.0"""
    return t * 100.0


def pct2rad(pct):
    """坡度百分数 -> 坡度角(rad)。"""
    return math.atan(pct / 100.0)


# ---------- 轮胎刚度 ----------
def kp_mm_per_kN2SI(v):
    """mm/kN -> m/N"""
    return (v / 1000.0) / 1000.0


def fmt(v, nd=2):
    """安全格式化：None/非法值返回 '—'"""
    try:
        if v is None:
            return "—"
        if isinstance(v, str):
            return v
        if math.isnan(v) or math.isinf(v):
            return "—"
        return f"{v:.{nd}f}"
    except Exception:
        return "—"
