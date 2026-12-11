"""Experimental three-circuit statics with explicit active suspensions.

This is not connected to the production stability solver. Coordinates and
loads are m/kN; each suspension in one circuit must have equal characteristics.
"""
import math
import numpy as np


def solve_three_circuits(suspensions, weight_kN, xg_m=0.0, yg_m=0.0):
    if not all(math.isfinite(v) for v in (weight_kN,xg_m,yg_m)) or weight_kN<=0:
        raise ValueError('荷载与重心参数无效')
    groups={key:[] for key in ('A','B','C')}
    seen=set()
    for x,y,group,active in suspensions:
        if group not in groups or not isinstance(active,bool) or not all(math.isfinite(v) for v in (x,y)):
            raise ValueError('悬架坐标或回路无效')
        if (x,y) in seen: raise ValueError('悬架位置重复')
        seen.add((x,y))
        if active: groups[group].append((x,y))
    if any(not entries for entries in groups.values()): raise ValueError('每个回路至少需要一个有效悬架')
    centroids={k:(sum(x for x,_ in v)/len(v),sum(y for _,y in v)/len(v)) for k,v in groups.items()}
    matrix=np.array([[1.,1.,1.],[*(centroids[k][0] for k in groups)],[*(centroids[k][1] for k in groups)]])
    if np.linalg.cond(matrix)>1e10: raise ValueError('回路合力点共线或接近共线')
    values=np.linalg.solve(matrix,np.array([weight_kN,weight_kN*xg_m,weight_kN*yg_m]))
    if min(values)<-1e-8*weight_kN: raise ValueError('重心超出支承范围，回路出现负反力')
    return {'centroids_m':centroids,'circuit_kN':dict(zip(groups,map(float,values))),
            'per_suspension_kN':{k:float(values[i])/len(groups[k]) for i,k in enumerate(groups)},
            'active_counts':{k:len(v) for k,v in groups.items()}}
