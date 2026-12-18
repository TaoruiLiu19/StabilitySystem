"""Display-only terminology for reports and comparisons.

The original solver logs and serialized project settings are retained for replay.
"""

_ALIASES = (
    ("风力作用高度超过教材查表范围，估算沿用最高档，请复核输入风力。", "侧风作用点高度超出历史参考系数表范围。估算沿用表内最高一档，请另行核实设计侧风。"),
    ("两方案的支承求解方法或教材计算口径不同，结果分别列示。", "两方案的支承求解方法或计算口径不同，结果分别列示。"),
    ("按教材风级估算", "按风级系数估算"),
    ("教材标准三点", "标准三点支承"),
    ("教材稳定性等级", "参考横向稳定性等级"),
    ("教材几何稳定角", "参考方法几何稳定角"),
    ("教材塌点校核", "参考方法塌点校核"),
    ("教材线性模型", "参考线性模型"),
    ("教材横向分级", "参考方法的横向分级"),
    ("教材横向指标", "参考方法的横向分级指标"),
    ("教材分级下限", "参考方法的横向分级下限"),
    ("教材计算口径", "参考计算口径"),
    ("原书口径", "历史参考口径"),
    ("原书表", "参考资料表"),
    ("教材表", "参考资料表"),
    ("原程序", "历史软件"),
    ("旧软件", "历史软件"),
    ("原书", "参考资料"),
    ("教材", "参考资料"),
)


def professional_text(text):
    """Use professional provenance labels without interpreting a model value."""
    if isinstance(text, str):
        for previous, current in _ALIASES:
            text = text.replace(previous, current)
    return text
