"""Rated single-suspension loads for uniform and mixed hydraulic layouts."""
import math


def parse_suspension_ratings(value, groups, default):
    if value is None:
        return default
    if not isinstance(value, dict) or set(value)-set('ABCDEF'):
        raise ValueError(f"回路额定载荷须对应 {'、'.join(groups)} 回路")
    limits = {}
    for group in groups:
        raw = value.get(group)
        if raw is None or isinstance(raw,str) and raw.strip()=='':
            limits[group] = default
            continue
        try:
            limit = float(raw)
        except (TypeError, ValueError, OverflowError):
            limit = math.nan
        if isinstance(raw,bool) or not math.isfinite(limit) or limit<=0:
            raise ValueError(f'{group} 回路单悬架额定载荷须大于零')
        limits[group] = limit
    return default if all(limit==default for limit in limits.values()) else limits


def suspension_rating(limits, group):
    return limits[group] if isinstance(limits,dict) else limits


def hydraulic_ratings(hydraulic):
    return hydraulic.get('circuit_limits_kN',hydraulic['limit_kN'])
