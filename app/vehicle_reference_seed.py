"""Reference-only road trailer types distributed with the workbench.

Lengths are metres; q_tyre counts the tyres on one suspension. These
historical vehicle parameters are reference values, not verified data for
a particular vehicle. Axle counts, total mass, centres of gravity, and
load limits are deliberately not specified.
"""
from typing import NamedTuple


SEED_MARKER = 'legacy-road-trailer-references-v1'
SEED_SOURCE = '随附旧库车型参考（历史挂车资料，实际车辆须另行核对）'


class ReferenceTrailer(NamedTuple):
    vehicle_name: str
    column_count: str
    a_m: float
    b_m: float
    d_m: float
    H0_m: float
    q_tyre: int


REFERENCE_TRAILERS = (
    ReferenceTrailer("GOLDHOLF INTER", "2纵列", 1.5, 1.78, 1.25, 0.3, 4),
    ReferenceTrailer("NICOLAS MDE55", "2纵列", 1.55, 1.82, 1.05, 0.3, 4),
    ReferenceTrailer("NICOLAS SGT1715", "2纵列", 1.6, 2.16, 1.08, 0.3, 4),
    ReferenceTrailer("SCHEUERLE Inter S0", "2纵列", 1.5, 1.78, 1.19, 0.3, 4),
    ReferenceTrailer("SCHEUERLE Inter S10", "2纵列", 1.5, 1.78, 1.19, 0.3, 4),
    ReferenceTrailer("SHUIGONG SS90", "2纵列", 1.6, 2.02, 1.07, 0.3, 4),
    ReferenceTrailer("TIANJIE TJV4", "2纵列", 1.55, 1.82, 1.08, 0.3, 4),
)
