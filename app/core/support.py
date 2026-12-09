# -*- coding: utf-8 -*-
"""挂车液压支承编点：合力位置计算 + 悬架回路分组。

合力位置算法说明
----------------
原书在多处写「根据式(2-1)可求得各点合力位置坐标」，但式(2-1)属于第二章。
本模块采用经反推并验证的算法：

    轴位   x_i = i·a        (i = 0 为最后轴)
    全车轴心 x̄ = (n-1)·a/2
    合力位置 = 该回路所辖轴的质心 − x̄
    y 坐标 = ±b/2（左 −，右 +）

该算法已验证：
    · 精确复现例3-1（两点在前）x_A=-6000、x_B=x_C=+3000
    · 精确复现例3-3（一点在前）x_A=+6000、x_B=x_C=-3000
    · 在常规编点(n1=n/3, n2=2n/3)下与式(3-34)的 x_A=n·a/3、x_C=-n·a/6 完全吻合
"""
from config import SUPPORT_MODES

MODE_3P_FRONT = "三点·一点在前两点在后"
MODE_3P_REAR = "三点·两点在前一点在后"
MODE_4P = "四点支承"
MODE_LONG = "长货车组"

# 回路颜色（与编点平面图一致）
GROUP_COLOR = {"A": "#d62728", "B": "#2ca02c", "C": "#5b8c9e", "D": "#9467bd"}
GROUP_LABEL = {"A": "一点(A)", "B": "二点(B)", "C": "三点(C)", "D": "四点(D)"}
GROUP_MARKER = {"A": "o", "B": "+", "C": "x", "D": "^"}


def _centroid(vals):
    return sum(vals) / len(vals) if vals else 0.0


def auto_layout(n, a, n1, n2, b, mode):
    """自动布点：返回各点合力位置（SI，m）。

    返回 dict: {"points": {"A": (x, y), ...}, "axes": {...}, "mode": mode}
    """
    n = int(n)
    a = float(a)
    b = float(b)
    xs = [i * a for i in range(n)]
    xbar = (n - 1) * a / 2.0

    n1 = int(n1)
    n2 = int(n2)
    if n1 <= 0 or n2 <= 0:
        raise ValueError("一点轴数 n1 与两点轴数 n2 必须为正")
    if n1 + n2 != n:
        # 允许不相等（非标准编点），但按给定值分组，仅提示
        pass

    if mode == MODE_3P_FRONT:
        a_axes = xs[n - n1:] if n1 <= n else xs[:n1]
        bc_axes = xs[:n2] if n2 <= n else xs
    elif mode == MODE_3P_REAR:
        a_axes = xs[:n1]
        bc_axes = xs[n - n2:] if n2 <= n else xs
    elif mode == MODE_4P:
        half = max(1, n // 2)
        front = xs[n - half:]
        rear = xs[:half]
        xf = _centroid(front) - xbar
        xr = _centroid(rear) - xbar
        return {
            "mode": mode,
            "points": {"A": (xf, -b / 2), "B": (xf, +b / 2),
                       "C": (xr, -b / 2), "D": (xr, +b / 2)},
            "axes": {"front": front, "rear": rear},
            "xbar": xbar,
        }
    else:
        raise ValueError("长货车组请使用手工输入编点坐标")

    xa = _centroid(a_axes) - xbar
    xbc = _centroid(bc_axes) - xbar
    return {
        "mode": mode,
        "points": {"A": (xa, 0.0), "B": (xbc, -b / 2), "C": (xbc, +b / 2)},
        "axes": {"A": a_axes, "BC": bc_axes},
        "xbar": xbar,
    }


def suspension_markers(n, a, n1, n2, b, mode):
    """生成编点平面图所需的悬架标记（SI，m）。

    每个元素 (x, y, group)。
    三点支承：
        A 回路 → 一点组的 n1 根轴，左右两纵列全占
        B 回路 → 两点组的 n2 根轴，左纵列(y<0)
        C 回路 → 两点组的 n2 根轴，右纵列(y>0)
    """
    n = int(n)
    a = float(a)
    b = float(b)
    n1 = int(n1)
    n2 = int(n2)
    xs = [i * a for i in range(n)]
    xbar = (n - 1) * a / 2.0
    px = [x - xbar for x in xs]

    markers = []
    if mode in (MODE_3P_FRONT, MODE_3P_REAR):
        if mode == MODE_3P_FRONT:
            a_idx = list(range(n - n1, n)) if n1 <= n else list(range(n))
            bc_idx = [i for i in range(n) if i not in a_idx][:n2]
        else:
            a_idx = list(range(0, n1)) if n1 <= n else list(range(n))
            bc_idx = [i for i in range(n) if i not in a_idx][:n2]
        for i in a_idx:
            markers.append((px[i], -b / 2, "A"))
            markers.append((px[i], +b / 2, "A"))
        for i in bc_idx:
            markers.append((px[i], -b / 2, "B"))
            markers.append((px[i], +b / 2, "C"))
    elif mode == MODE_4P:
        half = max(1, n // 2)
        for i in range(n):
            g = ("A" if px[i] >= 0 else "C") if False else None
            front = i >= n - half
            if front:
                markers.append((px[i], -b / 2, "A"))
                markers.append((px[i], +b / 2, "B"))
            else:
                markers.append((px[i], -b / 2, "C"))
                markers.append((px[i], +b / 2, "D"))
    return markers
