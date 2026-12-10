"""CAD-style support drawing, with real millimetre geometry and editable DXF entities."""
import math
from pathlib import Path
import ezdxf
from ezdxf.enums import TextEntityAlignment
from app.core.support import suspension_markers
from app.core.hydraulic_layout import OFF


def metric_dxf():
    doc = ezdxf.new('R2010', setup=True)
    doc.header['$INSUNITS'] = 4
    doc.header['$MEASUREMENT'] = 1
    doc.styles.new('CN', dxfattribs={'font': 'msyh.ttc'})
    return doc


def dimension_mm(layout, unit, p1, p2, base, angle=0):
    style = {'dimtxt':2.2*unit,'dimasz':1.6*unit,'dimexo':.8*unit,'dimexe':1.5*unit,'dimgap':.6*unit,
             'dimclrd':5,'dimclre':5,'dimclrt':5,'dimtad':1,'dimdec':1,'dimzin':8,'dimlfac':1,'dimtxsty':'CN'}
    dimension = layout.add_linear_dim(base=base,p1=p1,p2=p2,angle=angle,override=style,dxfattribs={'layer':'DIMENSIONS'})
    dimension.render()


class CadSheet:
    def __init__(self, unit, layers, dashed=()):
        self.unit = unit
        self.doc = metric_dxf()
        self.space = self.doc.modelspace()
        self.doc.header['$LWDISPLAY'] = True
        self.doc.linetypes.new('REFERENCE_DASH',dxfattribs={'pattern':[2.4*unit,1.5*unit,-.9*unit]})
        for name,color,weight,rgb in layers:
            props = {'color':color,'lineweight':weight}
            if name in dashed:
                props['linetype'] = 'REFERENCE_DASH'
            layer = self.doc.layers.new(name,dxfattribs=props)
            if rgb is not None:
                layer.rgb = rgb

    def text(self, label, x, y, size=2.35, layer='TEXT', align=TextEntityAlignment.LEFT):
        self.space.add_text(label,dxfattribs={'style':'CN','height':size*self.unit,'layer':layer}).set_placement((x,y),align=align)

    def line(self, start, end, layer):
        self.space.add_line(start,end,dxfattribs={'layer':layer})

    def path(self, points, layer, close=False):
        self.space.add_lwpolyline(points,close=close,dxfattribs={'layer':layer})

    def box(self, left, bottom, right, top, layer):
        self.path([(left,bottom),(right,bottom),(right,top),(left,top)],layer,close=True)

    def cross(self, x, y, layer, diagonal=False):
        r = 1.35*self.unit
        if diagonal:
            self.line((x-r,y-r),(x+r,y+r),layer)
            self.line((x-r,y+r),(x+r,y-r),layer)
        else:
            self.line((x-r,y),(x+r,y),layer)
            self.line((x,y-r),(x,y+r),layer)


def build_support_dxf(p, r):
    """Return an R2010 drawing. Real axle/point positions use mm; symbols are schematic."""
    doc = metric_dxf()
    for name, color in [('FRAME',7), ('TRAILER_OUTLINE',7), ('AXLES',8), ('GROUP_A',1), ('GROUP_B',5), ('GROUP_C',4), ('GROUP_D',6), ('GROUP_OFF',8), ('SUPPORT',7), ('CENTER',1), ('PROJECTION',6), ('DIMENSIONS',5), ('NOTES',7)]:
        doc.layers.new(name, dxfattribs={'color': color})
    doc.layers.get('GROUP_C').rgb = (30, 110, 134)
    doc.layers.get('GROUP_D').rgb = (83, 66, 145)
    doc.layers.get('PROJECTION').rgb = (123, 66, 146)
    msp = doc.modelspace()
    explicit = p.get('hydraulic_layout')
    hydraulic = r.get('hydraulic')
    groups = [circuit['group'] for circuit in hydraulic['circuits']] if hydraulic else 'ABC'
    n, pitch = int(p['n']), p['a_m'] * 1000
    columns = [y*1000 for y in explicit.column_y] if explicit else [-p['b_m']*500,p['b_m']*500]
    width = columns[-1]-columns[0]
    projection = (-hydraulic['projected_x_m']*1000,hydraulic['projected_y_m']*1000) if hydraulic else None
    span = (n - 1) * pitch
    xs = [(-span / 2) + i * pitch for i in range(n)]
    point_x = [-r[f'x{k}_mm'] for k in groups] + [-r['xg_mm']]
    if projection:
        point_x.append(projection[0])
    min_x, max_x = min([-(span/2)] + point_x), max([span/2] + point_x)
    size = max(max_x-min_x, width * 3, 3000)
    unit = size / 190
    text_h = 2.3 * unit
    marker = min(pitch * .12, width * .10, 1.5 * unit)
    left, right = -span/2, span/2
    top, bottom = width/2, -width/2
    margin_x, margin_top = 22*unit, 32*unit
    x0, x1 = min_x-margin_x, max_x+margin_x+16*unit
    if explicit:
        # Even a short, wide transporter needs room for both title-block columns.
        extra = max(0., 166*unit - (x1-x0)) / 2
        x0, x1 = x0-extra, x1+extra
        margin_top = 25*unit
    extra_y = (projection[1],r['yg_mm']) if projection else ()
    y0, y1 = min((bottom,*extra_y))-(42 if explicit else 54)*unit, max((top,*extra_y))+margin_top
    def line(a,b,layer): msp.add_line(a,b,dxfattribs={'layer':layer})
    def text(label, pos, height=text_h, layer='NOTES', align=TextEntityAlignment.LEFT, rotation=0):
        e=msp.add_text(str(label),dxfattribs={'layer':layer,'style':'CN','height':height,'rotation':rotation})
        e.set_placement(pos,align=align)
    def poly(points, layer, close=False): msp.add_lwpolyline(points,close=close,dxfattribs={'layer':layer})
    poly([(x0,y0),(x1,y0),(x1,y1),(x0,y1)],'FRAME',True)
    poly([(x0+2*unit,y0+2*unit),(x1-2*unit,y0+2*unit),(x1-2*unit,y1-2*unit),(x0+2*unit,y1-2*unit)],'FRAME',True)
    # The actual trailer envelope is not an input; this outline is a visual cue only.
    poly([(left-4*unit,bottom-2.5*unit),(right+4*unit,bottom-2.5*unit),
          (right+4*unit,top+2.5*unit),(left-4*unit,top+2.5*unit)],'TRAILER_OUTLINE',True)
    # Axle and longitudinal centre lines are references, not the trailer boundary.
    line((left-5*unit,0),(right+5*unit,0),'AXLES')
    for x in xs:
        line((x,bottom-2*unit),(x,top+2*unit),'AXLES')
    if not p.get('manual_points'):
        markers = explicit.positions() if explicit else suspension_markers(n,p['a_m'],p['n1'],p['n2'],p['b_m'],p['mode'])
        for x,y,g in markers:
            px, py = -x*1000, y*1000
            if g == OFF:
                msp.add_lwpolyline([(px-marker,py-marker),(px+marker,py-marker),
                                   (px+marker,py+marker),(px-marker,py+marker)],
                                  close=True,dxfattribs={'layer':'GROUP_OFF'})
                continue
            layer='GROUP_'+g
            msp.add_circle((px,py),marker,dxfattribs={'layer':layer})
            if g=='A': msp.add_circle((px,py),marker*.30,dxfattribs={'layer':layer})
            elif g=='B':
                line((px-marker*.55,py),(px+marker*.55,py),layer); line((px,py-marker*.55),(px,py+marker*.55),layer)
            elif g=='C':
                line((px-marker*.4,py-marker*.4),(px+marker*.4,py+marker*.4),layer); line((px-marker*.4,py+marker*.4),(px+marker*.4,py-marker*.4),layer)
            else:
                tip=marker*.60
                poly([(px-tip,py),(px,py-tip),(px+tip,py),(px,py+tip)],layer,True)
    pts=[(-r[f'x{k}_mm'],r[f'y{k}_mm']) for k in groups]
    footprint = [(-x*1000,y*1000) for x,y in hydraulic['footprint_m']] if hydraulic else pts
    poly(footprint,'SUPPORT',True)
    cx=sum(v[0] for v in pts)/len(pts); cy=sum(v[1] for v in pts)/len(pts)
    for label,(x,y) in zip(groups,pts):
        msp.add_circle((x,y),marker*.55,dxfattribs={'layer':'SUPPORT'})
        dx,dy=x-cx,y-cy; norm=math.hypot(dx,dy) or 1
        text(label,(x+dx/norm*4*unit,y+dy/norm*4*unit),height=2.7*unit,align=TextEntityAlignment.MIDDLE_CENTER)
    mx,my=-r['xg_mm'],r['yg_mm']
    msp.add_circle((mx,my),marker*.75,dxfattribs={'layer':'CENTER'})
    line((mx-2*unit,my),(mx+2*unit,my),'CENTER'); line((mx,my-2*unit),(mx,my+2*unit),'CENTER')
    text('重心',(mx+2.5*unit,my-4*unit),height=2*unit)
    if projection is None:
        line((mx,my),(mx,r['ME_mm']),'DIMENSIONS')
    elif math.hypot(projection[0]-mx,projection[1]-my)>1e-3:
        line((mx,my),projection,'PROJECTION')
        msp.add_circle(projection,marker*.75,dxfattribs={'layer':'PROJECTION'})
        text('坡面投影',(projection[0]+2.5*unit,projection[1]+2*unit),height=2*unit,layer='PROJECTION')
    # True measured dimensions, never dimensions of the schematic border.
    def dim(p1,p2,base,angle=0):
        dimension_mm(msp,unit,p1,p2,base,angle)
    dim((left,top),(right,top),(0,top+15*unit))
    if n>2:
        dim((xs[0],top),(xs[1],top),((xs[0]+xs[1])/2,top+7*unit))
    dim((right,bottom),(right,top),(right+10*unit,0),angle=90)
    if explicit and len(columns)>2:
        for lo,hi in zip(columns,columns[1:]):
            dim((right,lo),(right,hi),(right+4*unit,(lo+hi)/2),angle=90)
    text('前',(left-10*unit,0),height=2.3*unit,align=TextEntityAlignment.MIDDLE_CENTER)
    text('后',(right+4*unit,top+3*unit),height=2.3*unit)
    # Drawing notes and title block; model space is deliberately not assigned a paper scale.
    note_x=x0+4*unit
    split_x=x1-68*unit
    base=y0+2*unit
    line((x0+2*unit,y0+30*unit),(x1-2*unit,y0+30*unit),'FRAME')
    line((split_x,base),(split_x,y0+30*unit),'FRAME')
    line((split_x,y0+15*unit),(x1-2*unit,y0+15*unit),'FRAME')
    if explicit and len(groups)==4:
        legend='圆点 A   十字 B   斜十字 C   菱形 D   方框 停用'
    elif explicit:
        legend='圆点：A 回路   十字：B 回路   斜十字：C 回路   方框：停用'
    elif p.get('manual_points'):
        legend='手工输入合力坐标：未推定各轴悬架回路分组。'
    else:
        legend='圆点：一点组   十字：二点组   斜十字：三点组'
    text('说明', (note_x,y0+23*unit),height=2.1*unit)
    text(legend,(note_x,y0+17*unit),height=1.6*unit)
    text('尺寸单位：mm；轴线和纵列距按输入绘制。',(note_x,y0+12*unit),height=1.6*unit)
    text('悬架符号及车体外框为示意，外框非实际尺寸。',(note_x,y0+7*unit),height=1.6*unit)
    text('使用前请复核参数，图纸比例按实际打印设置。',(note_x,y0+3*unit),height=1.45*unit)
    title = '练习 · 液压支承编点平面图' if p.get('case',{}).get('training') else '液压支承编点平面图'
    text(title,(split_x+3*unit,y0+23*unit),height=2.4*unit)
    text('轴数：%d    轴距：%.0f mm' % (n,pitch),(split_x+3*unit,y0+10*unit),height=1.65*unit)
    text(f'{len(columns)} 纵列   外侧纵列距：{width:.0f} mm',(split_x+3*unit,y0+5*unit),height=1.65*unit)
    return doc


def save_dxf(doc, path):
    doc.saveas(str(path))


def preview_dxf(doc, path):
    """Render the same DXF entities to a white-background preview."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext, config
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.properties import LayoutProperties
    plt.rcParams['font.sans-serif']=['Microsoft YaHei','SimHei','SimSun']
    plt.rcParams['axes.unicode_minus']=False
    fig=plt.figure(figsize=(14,8),dpi=160)
    ax=fig.add_axes([0,0,1,1]); ax.set_axis_off(); ax.set_aspect('equal')
    ctx=RenderContext(doc)
    layout_props=LayoutProperties.from_layout(doc.modelspace()); layout_props.set_colors(bg='#FFFFFF')
    frontend=Frontend(ctx,MatplotlibBackend(ax),config=config.Configuration(background_policy=config.BackgroundPolicy.WHITE, color_policy=config.ColorPolicy.COLOR))
    frontend.draw_layout(doc.modelspace(),finalize=True,layout_properties=layout_props)
    fig.savefig(path,dpi=160,bbox_inches='tight',pad_inches=.1,facecolor='white')
    plt.close(fig)
