"""Editable plan sheets for hydraulic circuit failure and mechanical contact."""
from dataclasses import dataclass, field
import math

from ezdxf.enums import TextEntityAlignment as Align

from .drawing_data import circuit_points_m
from .cad import CadSheet, dimension_mm, dimension_trailer_outline
from .settled_trace import settled_supports
from ..core.plane import convex_hull
from ..core.suspension_rating import hydraulic_ratings, suspension_rating


FAULT_DRAWINGS = {
    'failure': ('回路失压筛查图','ST-02'),
    'collapse': ('机械限位首触图','ST-03'),
    'settled': ('完全失压静载图','ST-04'),
}


@dataclass
class FaultPanel:
    group: str
    state: str
    points: dict
    outline: list = field(default_factory=list)
    projection: tuple | None = None
    pivot: list = field(default_factory=list)
    stops: list = field(default_factory=list)
    released: bool = True
    rows: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    alert: bool = False
    unloaded: tuple = ()


def _force(value):
    return f'{value:.2f}' if value is not None else '—'


def _position(stop):
    return stop.get('projected_m',(stop['x_m'],stop['y_m']))


def _panels(hydraulic, kind):
    points = circuit_points_m(hydraulic)
    ratings = hydraulic_ratings(hydraulic)
    if kind=='failure':
        for case in hydraulic['failure_cases']:
            outline = convex_hull(points[k] for k in case['remaining'])
            yield FaultPanel(case['group'],case['state'],points,outline,case['projection_m'],
                             rows=[(f'{k} 回路单悬架',_force(v), '超载' if v>suspension_rating(ratings,k)+1e-9*hydraulic['normal_kN'] else '')
                                   for k,v in case['per_suspension_kN'].items()],
                             notes=['候选支承范围按移除失压回路绘制。'],alert=case['state']!='剩余三点静载满足')
        return
    for case in hydraulic['collapse']:
        if kind=='settled':
            result = case.get('settled',{})
            if 'support_m' not in result:
                yield _settled_without_contact(hydraulic,case,points)
                continue
            fixed = [(f'{k} 回路单悬架',_force(v),'超载' if k in result['overloaded_circuits'] else
                      '恢复承压' if k in result['reengaged_circuits'] else '卸载' if v<=1e-8 else '')
                     for k,v in result['per_suspension_kN'].items()]
            limits = [(f"限位 {p['axle']}/{p['column']}",_force(p['force_kN']),
                       f"压缩 {p['compression_mm']:.2f} mm"+(' · 超载' if p in result['overloaded_stops'] else
                       ' · 载荷待核' if 'limit_kN' in p and p['limit_kN'] is None else ''))
                      for p in result['contacts']]
            reference = '首触姿态' if result['reference']=='first_contact' else '运输姿态'
            total = math.fsum(row['force_kN'] for row in settled_supports(hydraulic,result))
            parameters = []
            for point in result['contacts']:
                if 'stiffness_kN_mm' in point:
                    limit = point['limit_kN']
                    capacity = f'允许 {limit:g} kN' if limit is not None else '允许载荷待核'
                    parameters.append(f"限位 {point['axle']}/{point['column']}  刚度 {point['stiffness_kN_mm']:g} kN/mm  {capacity}")
            yield FaultPanel(case['group'],result['state'],result['circuit_points_m'],result['support_m'],
                             result['projection_m'],stops=result['contacts'],rows=fixed+limits,
                             notes=[f"法向力合计 {total:.2f} kN",
                                    f"限位合计 {result['total_stops_kN']:.2f} kN",
                                    f"最小边线余量 {result['margin_m']*1000:.1f} mm",
                                    f"相对{reference}转角 {result['tilt_deg']:.3f}°",*parameters],
                             alert=bool(result['overloaded_circuits'] or result['overloaded_stops']),
                             unloaded=tuple(k for k,v in result['per_suspension_kN'].items() if v<=1e-8))
            continue
        limits = [(f"限位 {p['axle']}/{p['column']}",_force(case.get('stop_kN')),f"间隙 {p['gap_mm']:g} mm")
                  for p in case['contacts']]
        if hydraulic.get('stop_property_overrides') and 'stop_kN' in case:
            adopted = case['contacts'][0].get('limit_kN',hydraulic['stop_limit_kN'])
            term = ' · 载荷待核' if adopted is None else ' · 超载' if case['stop_kN']>adopted else ''
            title, force, gap = limits[0]
            limits[0] = title, force, gap+term
        notes = []
        if 'angle_deg' in case:
            notes.append(f"首触转角 {case['angle_deg']:.3f}°")
        if 'release_fraction' in case:
            notes.append(f"转移阶段反力释放 {case['release_fraction']:.1%}")
        residual = case.get('failed_remaining_kN',0.)
        if residual>0:
            notes.append(f'失压回路剩余反力 {residual:.2f} kN')
        if 'margin_m' in case:
            notes.append(f"最小边线余量 {case['margin_m']*1000:.1f} mm")
        if case.get('unknown_stops'):
            notes.append(f"{len(case['unknown_stops'])} 处限位资料待核")
        loads = case.get('per_suspension_kN',case.get('transfer_per_suspension_kN',{}))
        if not loads and case.get('remaining_state'):
            loads = next(entry['per_suspension_kN'] for entry in hydraulic['failure_cases'] if entry['group']==case['group'])
        rows = [(f'{k} 回路单悬架',_force(v),'超载' if v>suspension_rating(ratings,k) else '') for k,v in loads.items()]
        yield FaultPanel(case['group'],case['state'],points,case.get('support_m',case.get('load_paths_m',[])),
                         case.get('projection_m'),pivot=case['pivot_m'],stops=case['contacts'],released=residual<=0,
                         rows=rows+limits,notes=notes,
                         alert=case['state'] not in ('静力条件满足','载荷转移阶段首触','载荷转移完成，未触限位'))


def _settled_without_contact(hydraulic, case, points):
    status = case.get('settled',{}).get('state',case['state'])
    if case['state']=='载荷转移完成，未触限位':
        static = next(entry for entry in hydraulic['failure_cases'] if entry['group']==case['group'])
        loads = static['per_suspension_kN']
        ratings = hydraulic_ratings(hydraulic)
        return FaultPanel(case['group'],f"未触限位 · {static['state']}",points,
                          convex_hull(points[k] for k in static['remaining']),static['projection_m'],
                          rows=[(f'{k} 回路单悬架',_force(v),'超载' if v>suspension_rating(ratings,k)+1e-9*hydraulic['normal_kN'] else '')
                                for k,v in loads.items()],
                          notes=[f"法向力合计 {math.fsum(static['circuits_kN'].values()):.2f} kN",
                                 '限位未承压，按剩余回路计算。'],alert=static['state']!='剩余三点静载满足')
    return FaultPanel(case['group'],'静载待核',points,projection=case.get('projection_m'),notes=[status],alert=True)


FAULT_LAYERS = (
    ('FRAME',7,25,None),('PANEL',8,15,(130,148,168)),('TRAILER_OUTLINE',7,35,None),
    ('AXLES',8,13,(179,190,202)),('REFERENCE',8,18,(116,136,159)),
    ('BEARING_AREA',5,35,(33,86,145)),('HYDRAULIC',5,25,(32,82,137)),
    ('PIVOT',6,30,(103,68,142)),('LIMIT_STOP',6,35,(100,70,139)),
    ('PROJECTION',1,30,(170,58,41)),('DIMENSIONS',5,18,(42,84,134)),
    ('TEXT',7,18,None),('CAUTION',1,25,(168,57,37)),
)


def _draw_plan(sheet, panel, base, stations, columns, reference, outline):
    u = sheet.unit
    ox,oy = base
    def cad(point):
        return ox-1000*point[0],oy+1000*point[1]

    left,bottom = cad((stations[0],columns[0]))
    right,top = cad((stations[-1],columns[-1]))
    trailer = (left-3*u,bottom-3*u,right+3*u,top+3*u)
    if outline:
        trailer = (ox+outline[0],oy+outline[1],ox+outline[2],oy+outline[3])
        dimension_trailer_outline(sheet.space,u,trailer)
    sheet.box(*trailer,'TRAILER_OUTLINE')
    dimension_top = trailer[3] if outline else top
    dimension_right = trailer[2] if outline else right
    caption_y = trailer[1] if outline else bottom
    for station in stations:
        x,_ = cad((station,0.))
        sheet.line((x,bottom-2*u),(x,top+2*u),'AXLES')
    for column in columns:
        _,y = cad((0.,column))
        sheet.line((left-2*u,y),(right+2*u,y),'AXLES')
    sheet.text('车头',(left+right)/2,caption_y-10*u,size=2.,align=Align.CENTER)
    sheet.line(((left+right)/2-6*u,caption_y-9*u),((left+right)/2-12*u,caption_y-9*u),'TEXT')
    sheet.path([((left+right)/2-9.7*u,caption_y-8.1*u),((left+right)/2-12*u,caption_y-9*u),
                ((left+right)/2-9.7*u,caption_y-9.9*u)],'TEXT')
    dimension_mm(sheet.space,u,(left,top),(right,top),(left,dimension_top+16*u))
    if len(stations)>2:
        second,_ = cad((stations[1],0.))
        dimension_mm(sheet.space,u,(left,top),(second,top),(left,dimension_top+8*u))
    dimension_mm(sheet.space,u,(right,bottom),(right,top),(dimension_right+18*u,bottom),90)
    if len(columns)>2:
        for lo,hi in zip(columns,columns[1:]):
            y0,y1 = oy+lo*1000,oy+hi*1000
            dimension_mm(sheet.space,u,(right,y0),(right,y1),(dimension_right+9*u,y0),90)

    sheet.path([cad(p) for p in reference],'REFERENCE',close=True)
    if len(panel.outline)>1:
        sheet.path([cad(p) for p in panel.outline],'BEARING_AREA',close=len(panel.outline)>2)
    if panel.pivot:
        sheet.path([cad(p) for p in panel.pivot],'PIVOT')
    for group,point in panel.points.items():
        x,y = cad(point)
        if group==panel.group and panel.released:
            sheet.cross(x,y,'HYDRAULIC',diagonal=True)
        else:
            sheet.space.add_circle((x,y),1.05*u,dxfattribs={'layer':'HYDRAULIC'})
            if group in panel.unloaded:
                sheet.line((x-.75*u,y-.75*u),(x+.75*u,y+.75*u),'HYDRAULIC')
        sheet.text(group,x+1.8*u,y+1.7*u,layer='HYDRAULIC')
    for stop in panel.stops:
        x,y = cad(_position(stop))
        r = 1.15*u
        sheet.box(x-r,y-r,x+r,y+r,'LIMIT_STOP')
        sheet.text(f"{stop['axle']}/{stop['column']}",x+1.8*u,y-2.9*u,size=1.9,layer='LIMIT_STOP')
    if panel.projection is not None:
        x,y = cad(panel.projection)
        sheet.cross(x,y,'PROJECTION')


def _draw_panel(sheet, panel, origin, width, height, plot_width, offset, layout, reference, outline):
    u = sheet.unit
    x,y = origin
    divider = x+plot_width
    cap = y+height-10*u
    sheet.box(x,y,x+width,y+height,'PANEL')
    sheet.line((x,cap),(x+width,cap),'PANEL')
    sheet.line((divider,y),(divider,cap),'PANEL')
    sheet.text(f'{panel.group} 回路失压',x+3*u,cap+3*u,size=3.5)
    sheet.text(panel.state,x+width-3*u,cap+3*u,size=2.9,layer='CAUTION' if panel.alert else 'HYDRAULIC',align=Align.RIGHT)
    _draw_plan(sheet,panel,(x+offset[0],y+offset[1]),layout.station_x,layout.column_y,reference,outline)
    row_x,row_y = divider+3*u,cap-6*u
    amount_x = divider+43*u
    sheet.text('支承位置',row_x,row_y,size=2.5)
    sheet.text('静载 / kN',amount_x,row_y,size=2.5,align=Align.RIGHT)
    sheet.text('状态或位移',divider+47*u,row_y,size=2.5)
    sheet.line((row_x,row_y-2*u),(x+width-3*u,row_y-2*u),'PANEL')
    if not panel.rows:
        sheet.text('本工况未列支承反力',row_x,row_y-8*u,size=2.1)
    for i,(label,value,note) in enumerate(panel.rows,1):
        line_y = row_y-i*5.6*u-2*u
        layer = 'CAUTION' if note.endswith('超载') else 'TEXT'
        sheet.text(label,row_x,line_y,size=2.5,layer=layer)
        sheet.text(value,amount_x,line_y,size=2.5,layer=layer,align=Align.RIGHT)
        if note:
            sheet.text(note,divider+47*u,line_y,size=2.35,layer=layer)
    middle = row_y-(max(len(panel.rows),1)*5.6+6)*u
    if panel.notes:
        sheet.line((row_x,middle),(x+width-3*u,middle),'PANEL')
    for i,note in enumerate(panel.notes,1):
        sheet.text(note,row_x,middle-i*5.1*u,size=2.4)


def build_fault_dxf(params, hydraulic, kind, *, circuit=None):
    """Arrange the plan views by translation only, preserving real dimensions."""
    panels = [panel for panel in _panels(hydraulic,kind) if circuit is None or panel.group==circuit]
    if not panels:
        raise ValueError('当前图纸没有所选失压回路的工况')
    title,number = FAULT_DRAWINGS[kind]
    if circuit is not None:
        number = f'{number}-{circuit}'
    layout = params['hydraulic_layout']
    points = [(x,y) for x in (layout.station_x[0],layout.station_x[-1]) for y in (layout.column_y[0],layout.column_y[-1])]
    for panel in panels:
        points.extend(panel.points.values())
        points.extend(panel.outline)
        points.extend(_position(stop) for stop in panel.stops)
        if panel.projection is not None:
            points.append(panel.projection)
    x0,x1 = min(-p[0]*1000 for p in points),max(-p[0]*1000 for p in points)
    y0,y1 = min(p[1]*1000 for p in points),max(p[1]*1000 for p in points)
    outline = params.get('trailer_outline_mm')
    if outline:
        x0,x1 = min(x0,outline[0]),max(x1,outline[2])
        y0,y1 = min(y0,outline[1]),max(y1,outline[3])
    unit = max(x1-x0,y1-y0,3000)/100
    sheet = CadSheet(unit,FAULT_LAYERS,dashed=('REFERENCE','PIVOT'))
    plot_width = max(x1-x0+48*unit,105*unit)
    panel_width = plot_width+77*unit
    rows_height = max(31+5.6*max(1,len(p.rows))+5.1*len(p.notes) for p in panels)
    panel_height = max(y1-y0+(70 if outline else 52)*unit,rows_height*unit)
    columns = 2 if len(panels)==4 else len(panels)
    rows = math.ceil(len(panels)/columns)
    step_x,step_y = panel_width+5*unit,panel_height+5*unit
    margin = 5*unit
    width = columns*step_x+margin
    height = rows*step_y+42*unit
    offset = (12*unit-x0,(panel_height-(y1-y0)-14*unit)/2-y0)
    sheet.box(0,0,width,height,'FRAME')
    sheet.box(2*unit,2*unit,width-2*unit,height-2*unit,'FRAME')
    sheet.text(title,margin,height-12*unit,size=5.1)
    sheet.text(f'单回路失压 · {circuit} 回路' if circuit else '单回路失压 · 逐工况俯视比较',
               width-margin,height-11*unit,size=2.7,align=Align.RIGHT)
    for i,panel in enumerate(panels):
        origin = margin+(i%columns)*step_x,21*unit+(rows-1-i//columns)*step_y
        _draw_panel(sheet,panel,origin,panel_width,panel_height,plot_width,offset,layout,hydraulic['footprint_m'],outline)
    case = params.get('case',{})
    name = ' '.join(str(case.get('case_name') or '未命名项目').split()).replace('%%','% %')
    name = name[:30]+'…' if len(name)>30 else name
    trailer_legend = '车体实测外廓' if outline else '车体示意外框'
    sheet.text(f'黑线  {trailer_legend}    灰虚线  原支承    蓝线  校核范围',margin,13*unit,size=2.15)
    sheet.text('方框  限位    紫虚线  转轴    红十字  重心投影    带斜线圆圈  卸载',margin,8*unit,size=2.15)
    note = '模型空间按毫米绘制，车体外廓横向居中。' if outline else '模型空间按毫米绘制。尺寸以轴线和最外纵列为基准。'
    sheet.text(note,margin,4*unit,size=1.9)
    title_left,title_right = width-82*unit,width-2*unit
    sheet.box(title_left,2*unit,title_right,19*unit,'FRAME')
    sheet.line((title_left,10*unit),(title_right,10*unit),'FRAME')
    sheet.text(name,title_left+3*unit,12*unit,size=2.3)
    sheet.text(f'{number}    图面单位 mm    模型尺寸 1:1',title_left+3*unit,5*unit,size=2.15)
    sheet.doc.set_modelspace_vport(max(height,width/1.45)*1.05,center=(width/2,height/2))
    return sheet.doc
