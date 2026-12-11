"""Editable longitudinal beam drawings using the engineering calculation results."""
import math

from ezdxf.enums import TextEntityAlignment as Align

from .cad import CadSheet, dimension_mm


TITLES = {
    'loading': ('装载布置图','BE-01'), 'beam_forces': ('纵梁受力简图','BE-02'),
    'moment': ('纵向弯矩图','BE-03'), 'shear': ('纵向切向力图','BE-04'),
    'deflection': ('车架变形图','BE-05'),
}
LAYERS = (
    ('FRAME',7,25,None), ('TRAILER_OUTLINE',7,40,None), ('TEXT',7,18,None),
    ('PANEL',8,15,(144,159,176)), ('DIMENSIONS',5,18,(40,82,136)),
    ('AXES',8,18,(78,101,128)), ('GRID',8,13,(208,219,231)),
    ('CARGO',5,30,(48,102,155)), ('BRACKETS',5,25,(27,76,127)),
    ('OPEN_SUPPORT',6,20,(110,94,135)), ('REINFORCEMENT',5,32,(72,115,166)),
    ('CARGO_FORCE',1,25,(158,68,56)), ('CROSSBEAM_FORCE',5,25,(39,91,151)),
    ('RESPONSE',5,50,(33,88,146)), ('LOADED_PROFILE',6,25,(103,69,143)),
    ('LIMIT',1,20,(178,78,65)), ('EXTREME',6,28,(103,69,143)),
)


def _arrow(sheet, x, start, end, layer):
    head = .72*sheet.unit
    tail = end-math.copysign(1.55*head,end-start)
    sheet.line((x,start),(x,end),layer)
    sheet.path([(x-head,tail),(x,end),(x+head,tail)],layer)


def _reinforcement_ranges(beam):
    if beam.get('reinforcement_zones'):
        return [(zone['start_m'],zone['end_m']) for zone in beam['reinforcement_zones']]
    return [beam['reinforcement_m']] if beam['reinforcement_m'] else []


def _trailer(sheet, beam, x, y, length, *, wheels):
    u = sheet.unit
    sheet.box(x,y-1.3*u,x+length,y+1.3*u,'TRAILER_OUTLINE')
    pitch = beam['spacing_m']*1000
    if wheels:
        radius = min(.9*u,.20*pitch)
        for i in range(len(beam['axle_loads_kN'])):
            sheet.space.add_circle((x+(i+.5)*pitch,y-1.7*u-radius),radius,dxfattribs={'layer':'TRAILER_OUTLINE'})
    for first,last in _reinforcement_ranges(beam):
        start,end = x+1000*first,x+1000*last
        sheet.line((start,y),(end,y),'REINFORCEMENT')
        for point in (start,end):
            sheet.line((point,y-.65*u),(point,y+.65*u),'REINFORCEMENT')


def _bracket_table(sheet, beam, x, y, width):
    u = sheet.unit
    sheet.text('货物托架',x,y,size=3.)
    sheet.text('托架 / m',x,y-5.5*u,size=2.15)
    sheet.text('载荷 / kN',x+31*u,y-5.5*u,size=2.15,align=Align.RIGHT)
    sheet.text('状态',x+36*u,y-5.5*u,size=2.15)
    sheet.line((x,y-7.5*u),(x+width,y-7.5*u),'PANEL')
    for i,p in enumerate(beam['supports'],1):
        row = y-(7.9+i*4.35)*u
        state = f"脱空 {p['gap_mm']:.2f} mm" if p['gap_mm']>1e-6 else '承压' if p['force_kN']>1e-6 else '零载'
        sheet.text(f"{i} / {p['x_m']:.3f}",x,row,size=2.25)
        sheet.text(f"{p['force_kN']:.2f}",x+31*u,row,size=2.25,align=Align.RIGHT)
        sheet.text(state,x+36*u,row,size=2.15,layer='OPEN_SUPPORT' if p['gap_mm']>1e-6 else 'TEXT')
    note_y = y-(13.4+len(beam['supports'])*4.35)*u
    sheet.text(f"货物静重 {beam['cargo_weight_kN']:.2f} kN",x,note_y,size=2.25)
    sheet.text(f"重心距前端 {beam['cargo_xg_m']:.3f} m",x,note_y-4.4*u,size=2.25)
    ranges = _reinforcement_ranges(beam)
    if ranges:
        start,end = ranges[0]
        label = f'加强段 {start:.3f}–{end:.3f} m' if len(ranges)==1 else f'蓝线标注 {len(ranges)} 段加强区'
        sheet.text(label,x,note_y-8.8*u,size=2.2,layer='REINFORCEMENT')


def _draw_loading(sheet, beam, x, y, length):
    u = sheet.unit
    deck = y+32*u
    _trailer(sheet,beam,x,deck,length,wheels=True)
    front,rear = (x+1000*beam[key] for key in ('front_m','rear_m'))
    sheet.box(front,y+44*u,rear,y+61*u,'CARGO')
    if rear-front>=20*u:
        sheet.text('支点范围',(front+rear)/2,y+47*u,layer='CARGO',align=Align.CENTER)
    for i,support in enumerate(beam['supports'],1):
        px = x+1000*support['x_m']
        layer = 'BRACKETS' if support['force_kN']>1e-6 else 'OPEN_SUPPORT'
        sheet.line((px,deck+1.3*u),(px,y+44*u),layer)
        sheet.text(str(i),px,y+39*u+(i%2)*2.5*u,size=2.1,layer=layer,align=Align.CENTER)
    cg = x+1000*beam['cargo_xg_m']
    sheet.cross(cg,y+57*u,'CARGO_FORCE')
    sheet.text('货物重心',cg,y+64*u,layer='CARGO_FORCE',align=Align.CENTER)
    datums = (x,front,rear,x+length)
    for a,b in zip(datums,datums[1:]):
        if b-a>1e-7:
            dimension_mm(sheet.space,u,(a,deck-2*u),(b,deck-2*u),(a,y+17*u))
    dimension_mm(sheet.space,u,(x,deck-3*u),(x+length,deck-3*u),(x,y+8*u))
    sheet.text('前端横梁',x,y+1*u,size=2.1)
    sheet.text('后端横梁',x+length,y+1*u,size=2.1,align=Align.RIGHT)


def _draw_force_scheme(sheet, beam, x, y, length):
    u = sheet.unit
    deck = y+30*u
    _trailer(sheet,beam,x,deck,length,wheels=False)
    for i,p in enumerate(beam['supports'],1):
        px = x+1000*p['x_m']
        height = (.8 if i%2 else .95)*17*u
        if p['force_kN']>1e-8:
            _arrow(sheet,px,deck+height,deck+1.5*u,'CARGO_FORCE')
        sheet.text(str(i),px,deck+height+2*u,size=2.25,layer='CARGO_FORCE',align=Align.CENTER)
    loads = beam['crossbeam_loads_kN']
    for i,force in enumerate(loads):
        if abs(force)<=1e-8:
            continue
        near,far = deck-1.6*u,deck-12*u
        start,end = (far,near) if force>0 else (near,far)
        _arrow(sheet,x+i*beam['spacing_m']*1000,start,end,'CROSSBEAM_FORCE')
    dimension_mm(sheet.space,u,(x,deck-13*u),(x+length,deck-13*u),(x,y+8*u))
    sheet.text('前端横梁',x,y+1*u,size=2.1)
    sheet.text('后端横梁',x+length,y+1*u,size=2.1,align=Align.RIGHT)
    sheet.text('红箭头  货物托架力     蓝箭头  横梁反力增量',x,y+61*u,size=2.4)


def _crossbeam_table(sheet, beam, x, y, width):
    u = sheet.unit
    values = beam['crossbeam_loads_kN']
    rows = math.ceil(len(values)/5)
    column = width/5
    top = y+(7+rows*3.75)*u
    sheet.text('各横梁反力增量 / kN    0 为前端横梁',x,top,size=2.55)
    sheet.line((x,top-2*u),(x+width,top-2*u),'PANEL')
    for i,force in enumerate(values):
        anchor = x+(i//rows)*column
        at = top-(6+(i%rows)*3.75)*u
        sheet.text(str(i),anchor,at,size=2.05,layer='CROSSBEAM_FORCE')
        sheet.text(f'{force:+.2f}',anchor+.77*column,at,size=2.25,align=Align.RIGHT)


def _tick_step(span):
    tentative = span/5 if span>0 else .2
    base = 10**math.floor(math.log10(tentative))
    return next(base*amount for amount in (1,2,2.5,5,10) if base*amount>=tentative*(1-1e-12))


def _curve_data(beam, kind):
    limit = beam['limits']
    if kind=='moment':
        stations = {s['x'] for s in beam['shear_steps']}
        points = [(p['x'],p['moment']) for p in beam['curve'] if p['x'] in stations]
        limits = [(-limit['negative_limit'],'允许负弯矩')] if limit['negative_limit'] is not None else []
        if limit['positive_limit'] is not None:
            limits.append((limit['positive_limit'],'允许正弯矩'))
        return points,[],limits,('最大正弯矩','最小负弯矩'),'弯矩 / kN·m'
    if kind=='shear':
        points = [(s['x'],s[key]) for s in beam['shear_steps'] for key in ('left_kN','right_kN')]
        name, rating, labels = '剪力 / kN',limit['shear_limit'],('最大正剪力','最小负剪力')
        profile = []
    else:
        points = [(p['x'],p['deflection']) for p in beam['curve']]
        profile = [(p['x'],p['loaded_profile_mm']) for p in beam['curve']] if beam['camber_mm'] else []
        name, rating, labels = '相对变形 / mm',limit['deflection_limit'],('控制点变形',)
    limits = [(-rating,'负向限值'),(rating,'正向限值')] if rating is not None else []
    return points,profile,limits,labels,name


def _draw_response(sheet, beam, kind, x, y, length):
    u = sheet.unit
    points,profile,limits,names,unit_label = _curve_data(beam,kind)
    values = [0.,*(v for _,v in points),*(v for _,v in profile)]
    peak = max(abs(v) for v in values)
    tolerance = max(1.,peak)*1e-11
    visible_limits = [(v,label) for v,label in limits if peak<=tolerance or abs(v)<=1.5*peak]
    values.extend(v for v,_ in visible_limits)
    low,high = min(values),max(values)
    step = _tick_step(high-low)
    first = math.floor((0. if abs(low)<=tolerance else low)/step)
    last = math.ceil((0. if abs(high)<=tolerance else high)/step)
    if first==last:
        first,last = -2,2
    scale = 45*u/((last-first)*step)
    base = y+10*u-first*step*scale

    def plot_point(position, value):
        return x+1000*position,base+value*scale

    for i in range(first,last+1):
        v = i*step
        row = base+v*scale
        sheet.line((x,row),(x+length,row),'AXES' if i==0 else 'GRID')
        sheet.text(f'{v:.5g}',x-2*u,row-.9*u,size=2.08,align=Align.RIGHT)
    sheet.line((x,y+10*u),(x,y+55*u),'AXES')
    for i in range(6):
        station = x+i*length/5
        sheet.line((station,y+9*u),(station,y+55*u),'GRID')
        sheet.text(f'{i*beam["length_m"]/5:.4g}',station,y+5.9*u,size=2.05,align=Align.CENTER)
    sheet.text(unit_label,x,y+59*u,size=2.45)
    if profile:
        sheet.text('紫虚线  加载后线形',x+length,y+59*u,size=2.15,layer='LOADED_PROFILE',align=Align.RIGHT)
    sheet.text('距前端横梁 / m',x+length/2,y+.7*u,size=2.25,align=Align.CENTER)
    for v,_ in visible_limits:
        sheet.line(plot_point(0.,v),plot_point(beam['length_m'],v),'LIMIT')
    sheet.path([plot_point(position,value) for position,value in points],'RESPONSE')
    if profile:
        sheet.path([plot_point(position,value) for position,value in profile],'LOADED_PROFILE')

    data_x,data_y = x+length+14*u,y+60*u
    sheet.text('极值与校核',data_x,data_y,size=3.)
    entries = list(zip(names,beam['extremes'][kind]))
    if profile:
        entries.extend(zip(('线形最高点','线形最低点'),beam['extremes'].get('loaded_profile', ())))
    for i,(name,entry) in enumerate(entries,1):
        value,position = entry['value'],entry['x_m']
        valid = abs(value)>tolerance
        loaded = kind=='deflection' and i>len(names)
        regions=entry.get('regions_m',[(position,position)])
        if valid or loaded:
            for lo,hi in regions:
                a,b = plot_point((lo+hi)/2,value)
                if hi>lo:
                    sheet.line(plot_point(lo,value),plot_point(hi,value),'EXTREME')
                else:
                    sheet.space.add_circle((a,b),.8*u,dxfattribs={'layer':'EXTREME'})
                sheet.text(str(i),a,b+1.3*u,layer='EXTREME',align=Align.CENTER)
        row = data_y-(1+10*i)*u
        side = {'left':' · 前侧','right':' · 后侧'}.get(entry.get('side'),'')
        sign = f'{value:+.2f}' if valid else '0.00'
        sheet.text(f'{i}  {name}  {sign}',data_x,row,size=2.6,layer='EXTREME')
        if valid or loaded:
            distances = '、'.join(f'{lo:.3f}–{hi:.3f}' if hi>lo else f'{lo:.3f}' for lo,hi in regions[:2])
            suffix = f'等 {len(regions)} 处' if len(regions)>2 else ''
            description = f'距前端 {distances} m{suffix}'
            if len(regions)==1 and regions[0][0]==regions[0][1]:
                description += side
            sheet.text(description,data_x+3*u,row-4.4*u,size=1.95 if len(description)>32 else 2.15)
    row = data_y-(24+10*(len(entries)-1))*u
    if limits:
        for value,name in limits:
            sheet.text(f'{name}  {value:+.2f}',data_x,row,size=2.25,layer='LIMIT')
            row -= 4.5*u
    else:
        sheet.text('未填写允许值',data_x,row,size=2.25)
        row -= 4.5*u
    keys = {'moment':('positive','negative'),'shear':('shear',),'deflection':('deflection',)}[kind]
    checks = [beam['checks'][key] for key in keys if beam['checks'][key] is not None]
    if checks:
        state = '超出允许值' if not all(checks) else '所填限值均满足'
        sheet.text(state,data_x,row,size=2.45,layer='LIMIT' if not all(checks) else 'TEXT')
        row -= 5*u
    if len(visible_limits)<len(limits):
        sheet.text('超出图域的限值见上表',data_x,row,size=2.,layer='LIMIT')


def build_beam_dxf(params, beam, kind):
    length = beam['length_m']*1000
    u = max(length,3500)/135
    sheet = CadSheet(u,LAYERS,dashed=('LIMIT','LOADED_PROFILE','OPEN_SUPPORT'))
    left = -17*u
    notes_x = left+6*u
    divider = length+9*u
    right = divider+67*u
    force_table = (12+3.75*math.ceil(len(beam['crossbeam_loads_kN'])/5))*u if kind=='beam_forces' else 0.
    datum = 19*u+force_table
    height = datum+79*u
    title,code = TITLES[kind]
    sheet.box(left,0,right,height,'FRAME')
    sheet.box(left+2*u,2*u,right-2*u,height-2*u,'FRAME')
    sheet.text(title,notes_x,height-9*u,size=4.6)
    sheet.text('货物静载 · 整车纵梁合计',right-6*u,height-8*u,size=2.85,align=Align.RIGHT)
    sheet.line((notes_x,datum+67*u),(right-6*u,datum+67*u),'PANEL')
    sheet.line((divider,datum),(divider,datum+67*u),'PANEL')
    if kind in ('loading','beam_forces'):
        if kind=='loading':
            _draw_loading(sheet,beam,0.,datum,length)
            remark = '尺寸从前端横梁起算。车体与货物支点范围为示意。'
        else:
            _draw_force_scheme(sheet,beam,0.,datum,length)
            _crossbeam_table(sheet,beam,notes_x,17*u,right-left-12*u)
            remark = '尺寸从前端横梁起算。箭头长度为示意，反力以表中数值为准。'
        _bracket_table(sheet,beam,divider+4*u,datum+60*u,58*u)
    else:
        _draw_response(sheet,beam,kind,0.,datum,length)
        remark = '沿车长按毫米绘制。纵坐标用于显示计算值，读数采用图示单位。'
    project = ' '.join(str(params.get('case',{}).get('case_name') or '未命名项目').split()).replace('%%','% %')
    if len(project)>26:
        project = project[:26]+'…'
    stamp = divider
    sheet.box(stamp,2*u,right-2*u,16*u,'FRAME')
    sheet.line((stamp,8*u),(right-2*u,8*u),'FRAME')
    sheet.text(project,stamp+2*u,10*u,size=2.15)
    sheet.text(f'{code}    模型空间 mm',stamp+2*u,4*u,size=2.2)
    sheet.text(remark,notes_x,11*u,size=2.23)
    sheet.text('模型计入货物静载，车辆自重和运行冲击须另行校核。',notes_x,5*u,size=2.12)
    sheet.doc.set_modelspace_vport(max(height,(right-left)/1.65)*1.05,center=((right+left)/2,height/2))
    return sheet.doc
