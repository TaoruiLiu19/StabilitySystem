# -*- coding: utf-8 -*-
"""表3-1 ~ 表3-5 的查表与插值。"""
from config import (TABLE_3_1, TABLE_3_2_MU_S, TABLE_3_3_MU_Z,
                    TABLE_3_4_WIND, TABLE_3_5)


def mu_s(shape_key):
    """表3-2 风载体形系数。"""
    return TABLE_3_2_MU_S.get(shape_key, 1.3)


def mu_z(terrain, height_m):
    """表3-3 风压高度变化系数。

    按「不小于风载作用点高度」的最小档位取值（保守）；超过表列最大高度时
    取最大档并在外层提示外插。
    """
    row = TABLE_3_3_MU_Z.get(terrain, TABLE_3_3_MU_Z["B"])
    hs = sorted(row.keys())
    for h in hs:
        if height_m <= h:
            return row[h], h, False
    return row[hs[-1]], hs[-1], True


def wind_speed(level):
    """表3-4 风级 -> 风速(m/s)，取该级上限（保守）。"""
    if level in TABLE_3_4_WIND:
        return TABLE_3_4_WIND[level][1]
    return TABLE_3_4_WIND[6][1]


def allowance_phi(level_code):
    """表3-1 允许稳定角 [φ]，返回 (角度°, 坡度%)。"""
    d = TABLE_3_1.get(level_code)
    if not d:
        return None, None
    return d["phi_deg"], d["tan_pct"]


def eval_level_base(code):
    """表3-5 某级别的基准值，返回 (角度°, 坡度%)。"""
    d = TABLE_3_5.get(code)
    if not d:
        return None, None
    return d["base_deg"], d["tan_pct"]
