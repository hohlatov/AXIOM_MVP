"""Exact practice for OGE 16, with metric diagrams and three forms per level."""
import math
from .circle_foundations import alternative
import sympy as sp
from .triangle_layout import vary_layout
from .triangle_practice import fmt, label, legs

REVISION = 'circle-path-v2-foundations'
STAGES = {
    '10.4.1.s1': 'Радиус и диаметр',
    '10.4.2.s1': 'Центральный угол и дуга',
    '10.4.2.s2': 'Вписанный угол',
    '10.4.2.s3': 'Угол, опирающийся на диаметр',
    '10.4.1.s2': 'Хорда и расстояние до центра',
    '10.4.3.s1': 'Радиус и касательная',
    '10.4.3.s2': 'Две касательные из одной точки',
    '10.4.2.s4': 'Вписанный четырёхугольник',
    '10.4.1.inscribed_circumscribed': 'Квадрат, треугольник и окружность',
    '10.4.3.s3': 'Четырёхугольник с вписанной окружностью',
    '10.4.1.chord_products': 'Пересекающиеся хорды',
    '10.4.3.secant_product': 'Касательная и секущая',
}


def polar(deg,r=8):
    t=math.radians(deg)
    return [float(r)*math.cos(t),float(r)*math.sin(t)]


def angle(v,a,b,value='?'):
    return dict(vertex=v,from_=a,to=b,label=f'{value}°' if value!='?' else value)


def measure(a,b,value):
    return dict(from_=a,to=b,label=label(value))


def diagram(points, lines, r=8, *, angles=(), right=(), measures=(), equal=()):
    return dict(type='circle_practice',points=points,segments=lines,
                circle=dict(center=[0,0],radius=float(r)),angles=list(angles),
                right_angles=[dict(vertex=v,from_=a,to=b) for v,a,b in right],
                measures=list(measures),equal_sides=list(equal),
                description='Чертёж к задаче об окружности. Дуги углов, длины и прямые углы отмечены у соответствующих точек.')


def variant(stage, level, i):
    mode=i%3
    n=i//3+3*level
    if stage=='10.4.1.s1':
        r=sp.Rational(n+3,2 if level==3 else 1)
        data=[(f'Радиус OA равен ${fmt(r)}$. Найди диаметр AB.',2*r,[measure('O','A',r)]),
              (f'Диаметр AB равен ${fmt(2*r)}$. Найди радиус OA.',r,[measure('A','B',2*r)]),
              (f'Хорда AB проходит через центр O. Её длина равна ${fmt(2*r)}$. Найди OB.',r,[measure('A','B',2*r)])]
        text,answer,marks=data[mode]
        g=diagram({'A':[-float(r),0],'B':[float(r),0],'O':[0,0]},[['A','B']],r,measures=marks)
        return 'Дана окружность с центром O. '+text,answer,g
    if stage in ('10.4.2.s1','10.4.2.s2'):
        a=32+4*n+2*mode
        pts={'O':[0,0],'A':polar(-a/2),'B':polar(a/2),'C':polar(150+3*(i%8))}
        if stage=='10.4.2.s1':
            if mode==0:text=f'Меньшая дуга AB равна {a}°. Найди центральный угол AOB.';answer=a;marks=[angle('O','A','B')]
            elif mode==1:text=f'Центральный угол AOB равен {a}°. Найди градусную меру меньшей дуги AB.';answer=a;marks=[angle('O','A','B',a)]
            else:text=f'Большая дуга AB равна {360-a}°. Найди меньший угол AOB.';answer=a;marks=[angle('O','A','B')]
            return 'O — центр окружности. '+text,answer,diagram({k:v for k,v in pts.items() if k!='C'},[['O','A'],['O','B']],angles=marks)
        if mode==0:text=f'Меньшая дуга AB равна {a}°. Точка C лежит на большей дуге AB. Найди вписанный угол ACB.';answer=a//2;marks=[angle('C','A','B')]
        elif mode==1:text=f'Вписанный угол ACB равен {a//2}°. Найди градусную меру дуги AB, не содержащей C.';answer=a;marks=[angle('C','A','B',a//2)]
        else:text=f'Центральный угол AOB равен {a}°. Точка C лежит на большей дуге AB. Найди угол ACB.';answer=a//2;marks=[angle('O','A','B',a),angle('C','A','B')]
        lines=[['C','A'],['C','B']]
        if mode==2:lines += [['O','A'],['O','B']]
        else:pts.pop('O')
        return text,answer,diagram(pts,lines,angles=marks)
    if stage=='10.4.2.s3':
        a=24+2*n+mode
        pts={'A':polar(180),'B':polar(0),'C':polar(2*a)}
        if mode==0:text=f'AB — диаметр окружности, C лежит на окружности. Угол CAB равен {a}°. Найди угол ABC.';answer=90-a;marks=[angle('A','C','B',a),angle('B','A','C')]
        elif mode==1:text=f'Треугольник ABC вписан в окружность, AB — диаметр. Угол ABC равен {90-a}°. Найди угол BAC.';answer=a;marks=[angle('B','A','C',90-a),angle('A','B','C')]
        else:text=f'AB — диаметр окружности. Точка C лежит на окружности, угол BAC равен {a}°. На сколько градусов угол BCA больше угла BAC?';answer=90-a;marks=[angle('A','B','C',a),angle('C','A','B')]
        return text,answer,diagram(pts,[['A','B'],['B','C'],['C','A']],angles=marks)
    if stage=='10.4.1.s2':
        x,y,r=legs(12+(i//3)%12,level)
        pts={'O':[0,0],'A':[-float(x),float(y)],'B':[float(x),float(y)],'H':[0,float(y)]}
        if mode==0:text=f'Радиус окружности равен ${fmt(r)}$, расстояние от центра O до хорды AB равно ${fmt(y)}$. Найди AB.';answer=2*x;marks=[measure('O','A',r),measure('O','H',y)]
        elif mode==1:text=f'Хорда AB равна ${fmt(2*x)}$, радиус окружности равен ${fmt(r)}$. Найди расстояние от центра O до AB.';answer=y;marks=[measure('A','B',2*x),measure('O','A',r)]
        else:text=f'Длина хорды AB равна ${fmt(2*x)}$, расстояние от центра O до неё равно ${fmt(y)}$. Найди радиус.';answer=r;marks=[measure('A','B',2*x),measure('O','H',y)]
        return text,answer,diagram(pts,[['A','B'],['O','A'],['O','H']],r,right=[('H','A','O')],measures=marks)
    if stage in ('10.4.3.s1','10.4.3.s2','10.4.3.secant_product'):
        # A and B are the two contact points of tangents from P.
        r,t,h=legs(i//3+(12 if level==3 else 0),level)
        if stage=='10.4.3.s2':
            factor=sp.Rational(n+1,t);r,t,h=r*factor,t*factor,h*factor
        px=float(h);ax=float(r*r/h);ay=float(r*t/h)
        pts={'O':[0,0],'P':[px,0],'A':[ax,ay],'B':[ax,-ay]}
        if stage=='10.4.3.s1':
            opts=[(f'Радиус OA равен ${fmt(r)}$, OP равен ${fmt(h)}$. Найди длину касательной PA.',t,[measure('O','A',r),measure('O','P',h)]),
                  (f'Касательная PA равна ${fmt(t)}$, OP равен ${fmt(h)}$. Найди радиус OA.',r,[measure('P','A',t),measure('O','P',h)]),
                  (f'Радиус OA равен ${fmt(r)}$, касательная PA равна ${fmt(t)}$. Найди OP.',h,[measure('O','A',r),measure('P','A',t)])]
            text,answer,marks=opts[mode];pts.pop('B')
            return 'PA касается окружности с центром O в точке A. '+text,answer,diagram(pts,[['O','A'],['A','P'],['P','O']],r,right=[('A','O','P')],measures=marks)
        if stage=='10.4.3.s2':
            opts=[(f'PA = ${fmt(t)}$. Найди PB.',t),
                  (f'Сумма длин PA и PB равна ${fmt(2*t)}$. Найди PA.',t),
                  (f'PA = ${fmt(t)}$. Найди сумму PA и PB.',2*t)]
            text,answer=opts[mode];pts.pop('O')
            return 'Из точки P к окружности проведены касательные PA и PB. '+text,answer,diagram(pts,[['P','A'],['P','B']],r,measures=[measure('P','A',t)] if mode!=1 else [])
        pts.pop('B')
        pts.update(B=[float(r),0],C=[-float(r),0])
        e=h-r;w=h+r
        opts=[(f'$PB={fmt(e)}$, $PC={fmt(w)}$. Найди PA.',t,[measure('P','B',e),measure('P','C',w)]),
              (f'$PA={fmt(t)}$, $PB={fmt(e)}$. Найди PC.',w,[measure('P','A',t),measure('P','B',e)]),
              (f'$PA={fmt(t)}$, $PC={fmt(w)}$. Найди длину хорды BC.',w-e,[measure('P','A',t),measure('P','C',w)])]
        text,answer,marks=opts[mode]
        return 'Из точки P проведены касательная PA и секущая PBC; B ближе к P, чем C. '+text,answer,diagram(pts,[['P','A'],['P','C']],r,measures=marks)
    if stage=='10.4.2.s4':
        a=55+4*n+mode
        pts={'A':polar(180),'B':polar(a),'C':polar(0),'D':polar(-a)}
        # At A the sides intercept arc BCD of 2a degrees.
        if mode==0:text=f'Угол BAD равен {a}°. Найди угол BCD.';answer=180-a;marks=[angle('A','B','D',a),angle('C','B','D')]
        elif mode==1:text=f'Угол BCD равен {180-a}°. Найди угол BAD.';answer=a;marks=[angle('C','B','D',180-a),angle('A','B','D')]
        else:text=f'Угол BAD равен {a}°. Найди, на сколько градусов угол BCD больше угла BAD.';answer=180-2*a;marks=[angle('A','B','D',a),angle('C','B','D')]
        if mode==2 and a>=90:
            text=f'Угол BAD равен {a}°. Найди, на сколько градусов угол BAD больше угла BCD.';answer=2*a-180
        return 'Четырёхугольник ABCD вписан в окружность. '+text,answer,diagram(pts,[['A','B'],['B','C'],['C','D'],['D','A']],angles=marks)
    if stage=='10.4.1.inscribed_circumscribed':
        r=sp.Rational(n+2,2 if level==3 else 1)
        inside=(i//3+level)%2==0
        if not inside and mode==0:
            a,b,d=legs(12+i//3,level)
            pts={'A':[-float(d)/2,0],'B':[float(d)/2,0],'C':[float(a*a/d-d/2),float(a*b/d)],'O':[0,0]}
            return (rf'Прямоугольный треугольник ABC с прямым углом C вписан в окружность. $AC={fmt(a)}$, $BC={fmt(b)}$. Найди радиус окружности.',d/2,
                diagram(pts,[['A','B'],['A','C'],['B','C']],d/2,right=[('C','A','B')],measures=[measure('A','C',a),measure('B','C',b)]))
        side=2*r if inside else r*sp.sqrt(2)
        edge=float(side)/2
        pts={'A':[-edge,-edge],'B':[edge,-edge],'C':[edge,edge],'D':[-edge,edge],'O':[0,0]}
        if inside:
            texts=[f'Радиус окружности равен ${fmt(r)}$. Найди диагональ AC.',f'Сторона квадрата равна ${fmt(side)}$. Найди радиус окружности.',f'Радиус окружности равен ${fmt(r)}$. Найди площадь квадрата.']
            answers=[side*sp.sqrt(2),r,side**2];intro='В квадрат ABCD вписана окружность. '
        else:
            texts=[f'Радиус окружности равен ${fmt(r)}$. Найди сторону квадрата.',f'Диагональ AC равна ${fmt(2*r)}$. Найди радиус окружности.',f'Радиус окружности равен ${fmt(r)}$. Найди площадь квадрата.']
            answers=[side,r,side**2];intro='Квадрат ABCD вписан в окружность. '
        return intro+texts[mode],answers[mode],diagram(pts,[['A','B'],['B','C'],['C','D'],['D','A'],['A','C']],r)
    if stage=='10.4.3.s3':
        r=sp.Rational(n+1,2 if level==3 else 1)
        u,v,w=[(3,4,5),(5,12,13),(8,15,17),(20,21,29)][(i//3)%4]
        x1=r*(w+v)/u;x2=r*(w-v)/u
        pts={'A':[-float(r),-float(r)],'B':[float(x1),-float(r)],
             'C':[float(x2),float(r)],'D':[-float(r),float(r)]}
        ab,bc,cd,da=r+x1,2*r*w/u,r+x2,2*r
        lengths=[('A','B',ab),('B','C',bc),('C','D',cd),('D','A',da)]
        missing=[3,1,2][mode]
        known=[m for j,m in enumerate(lengths) if j!=missing]
        text='В четырёхугольник ABCD вписана окружность. '+', '.join(f'${a}{b}={fmt(value)}$' for a,b,value in known)+'. Найди '+''.join(lengths[missing][:2])+'.'
        return text,lengths[missing][2],diagram(pts,[['A','B'],['B','C'],['C','D'],['D','A']],r,
                                                measures=[measure(*m) for m in known])
    if stage=='10.4.1.chord_products':
        p=2+(i//3)%3;q=p+level+1;k=n+1;l=k+1+mode
        a,b,c,d=p*k,q*l,p*l,q*k
        # With equal products, these endpoints are concyclic.
        center=((b-a)/2,(d-c)/2);r=math.hypot(-a-center[0],-center[1])
        pts={name:[x-center[0],y-center[1]] for name,(x,y) in
             dict(A=(-a,0),B=(b,0),C=(0,-c),D=(0,d),H=(0,0)).items()}
        opts=[(f'AH = {a}, HB = {b}, CH = {c}. Найди HD.',d,[measure('A','H',a),measure('H','B',b),measure('C','H',c)]),
              (f'AH = {a}, CH = {c}, HD = {d}. Найди длину хорды AB.',a+b,[measure('A','H',a),measure('C','H',c),measure('H','D',d)]),
              (f'AB = {a+b}, AH = {a}, CH = {c}. Найди HD.',d,[measure('A','B',a+b),measure('A','H',a),measure('C','H',c)])]
        text,answer,marks=opts[mode]
        return 'Хорды AB и CD пересекаются в точке H. '+text,answer,diagram(pts,[['A','B'],['C','D']],r,measures=marks)
    raise ValueError(stage)


def add_variants(cards):
    for sid,title in STAGES.items():
        sub=sid.rsplit('.',1)[0]
        for level in (1,2,3):
            for i in range(32 if level==1 else 24):
                if i>=24:
                    text,answer,graph=alternative(sid,i-24,variant,polar=polar,angle=angle,measure=measure,diagram=diagram,fmt=fmt)
                else:
                    text,answer,graph=variant(sid,level,i)
                text,_,graph=vary_layout(level,i,text,[],graph,vertex_pattern="A-FHKLMOP")
                ident=f'kb:{sub}:P16V-{sid.rsplit(".",1)[-1]}-{level}-{i:02}'
                cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic='Окружность и круг',
                    subtopic=title,subtopic_id=sub,skill_id=sid,skill=title,difficulty=level,
                    statement=text,answer=str(sp.simplify(answer)),answer_type='number',
                    solution='',graph_spec=graph,requires_solution=False,requires_graph=False,
                    workspace_type='short',oge_task_numbers=[16],practice_revision=REVISION,
                    circle_practice=True,circle_form=3 if i>=24 else i%3,circle_layout=i%12,
                    geometry_number=16,geometry_branch='varied',geometry_family=f'varied:{sid}:{3 if i>=24 else i%3}',geometry_plan=[],
                    unit_help='Запиши ответ числом без единиц измерения. Корни и дроби записывай точно.')


def rank(card,previous,pool):
    recent=[p for p in previous[-5:] if p.get('circle_practice') and p['skill_id']==card['skill_id'] and p['difficulty']==card['difficulty']]
    return (card['circle_form']!=0 if not recent and card['difficulty']==1 else 0,
            sum(p['circle_form']==card['circle_form'] for p in recent[-3:]),
            sum(p['circle_layout']==card['circle_layout'] for p in recent),
            sum(p['answer']==card['answer'] for p in recent))
