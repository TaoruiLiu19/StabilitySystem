"""Whole-vehicle cargo-load beam diagrams; units kN and metres."""
from io import BytesIO
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle


def render_beam_chart(b, kind):
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun']
    plt.rcParams['axes.unicode_minus'] = False
    fig, ax = plt.subplots(figsize=(10, 3.8), dpi=150)
    fig.patch.set_facecolor('white')
    length=b['length_m']; a=b['spacing_m']; front=b['front_m']; rear=b['rear_m']
    cross=b['crossbeam_loads_kN']; fa=b['front_force_kN']; fb=b['rear_force_kN']
    if kind in ('loading','beam_forces'):
        ax.set_xlim(-length*.06,length*1.06); ax.set_ylim(-1.3,2.4); ax.axis('off')
        ax.add_patch(Rectangle((0,-.13),length,.26,fill=False,edgecolor='#1e293b',linewidth=2))
        for i in range(len(cross)-1):
            ax.add_patch(Circle(((i+.5)*a,-.37), min(a*.12,length*.012), fill=False,color='#334155',lw=1.4))
        if kind=='loading':
            ax.add_patch(Rectangle((front,.45),rear-front,1.1,facecolor='#edf4fd',edgecolor='#2563a8',linewidth=1.8))
            ax.text((front+rear)/2,1,'货物（示意）',ha='center',va='center',color='#1e4d81',fontsize=12)
            for x in (front,rear): ax.plot([x,x],[.15,.45],color='#24364b',lw=3)
            ax.plot(b['cargo_xg_m'],1.28,marker='+',ms=11,mew=2,color='#b04e43')
            ax.text(b['cargo_xg_m'],1.52,'货物重心',ha='center',color='#a34c42')
            ax.set_title('装载示意图',loc='left',weight='bold',color='#173b68',fontsize=14)
        else:
            for x,f in ((front,fa),(rear,fb)):
                ax.annotate('',xy=(x,.16),xytext=(x,1.45),arrowprops=dict(arrowstyle='-|>',color='#b14d42',lw=1.5))
                ax.text(x,1.55,f'{f:.1f} kN',ha='center',color='#a8473f',fontsize=9)
            for i,f in enumerate(cross):
                if f>0: ax.annotate('',xy=(i*a,-.16),xytext=(i*a,-.85),arrowprops=dict(arrowstyle='-|>',color='#2563a8',lw=1.1))
            ax.text(length/2,-1.18,'向上：横梁反力  ·  向下：货物支点力',ha='center',color='#526781')
            ax.set_title('纵梁受力简图',loc='left',weight='bold',color='#173b68',fontsize=14)
        ax.text(0,-1.05,'前端',ha='left',color='#65768a'); ax.text(length,-1.05,'后端',ha='right',color='#65768a')
    else:
        forces=[(i*a,f) for i,f in enumerate(cross)]+[(front,-fa),(rear,-fb)]
        if kind=='moment':
            pts=b['curve']; x=[p['x'] for p in pts]; y=[p['moment'] for p in pts]; title='纵向弯矩图'; unit='弯矩 / kN·m'
        else:
            locations=sorted(set([0.,length]+[x for x,_ in forces])); x=[];y=[];v=0
            for pos in locations:
                x.extend([pos,pos]); y.append(v); v+=sum(f for q,f in forces if abs(q-pos)<1e-9); y.append(v)
            title='纵向切向力图';unit='切向力 / kN'
        ax.plot(x,y,color='#255fa8',lw=2);ax.fill_between(x,y,0,color='#dbe9fa',alpha=.8)
        ax.axhline(0,color='#4f647c',lw=.8);ax.grid(axis='y',color='#e4ebf3');ax.set_xlim(0,length)
        ax.set_xlabel('距前端横梁 / m',color='#526781');ax.set_ylabel(unit,color='#526781');ax.set_title(title,loc='left',weight='bold',color='#173b68',fontsize=14)
        for side in ('top','right'): ax.spines[side].set_visible(False)
        ax.tick_params(colors='#526781',labelsize=9)
    fig.text(.07,.02,'货物静载 · 整车纵梁合计 · 不含车辆自重与动力效应',fontsize=8,color='#74859a')
    fig.tight_layout(rect=(0,.05,1,1)); data=BytesIO();fig.savefig(data,format='png',dpi=150,facecolor='white');plt.close(fig);return data.getvalue()
