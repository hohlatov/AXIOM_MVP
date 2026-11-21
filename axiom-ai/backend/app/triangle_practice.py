"""Exact OGE 15 geometry practice, separate from the exam variant bank."""
import math
from .triangle_layout import vary_layout
from .triangle_foundations import alternative
import sympy as sp
from .power_root_math import parse,equivalent

REVISION='triangle-path-v4-foundations'
ANGLES=[('10.2.1.s1','Сумма углов'),('10.2.1.s3','Равнобедренный треугольник'),('10.2.1.s2','Внешний угол'),('10.2.1.s4','Угол между высотой и стороной')]
RIGHT=[('10.2.3.s3','Гипотенуза'),('10.2.3.s2','Катет'),('10.2.3.sin_ratio','Синус острого угла'),('10.2.3.tan_ratio','Тангенс острого угла'),('10.2.3.circumradius','Радиус и гипотенуза')]
SEGMENTS=[('10.2.6.median','Медиана и середина стороны'),('10.2.4.midline','Средняя линия'),('10.2.6.equilateral_height','Высота, медиана и биссектриса'),('10.2.6.equilateral_radius','Окружность равностороннего треугольника'),('10.2.6.sines_radius','Сторона, угол и радиус')]
COORDINATES=[('10.5.1.s1','Расстояние между точками'),('10.5.1.midline','Средняя линия по координатам'),('10.5.1.median','Медиана по координатам')]
BRANCHES={'angles':ANGLES,'right':RIGHT,'segments':SEGMENTS,'coordinates':COORDINATES}
BRANCH_TITLES={'angles':'Углы треугольника','right':'Прямоугольный треугольник','segments':'Отрезки и окружность','coordinates':'Координаты'}
from .triangle_extra_practice import EXTRA_BRANCHES,EXTRA_TITLES
for branch,stages in EXTRA_BRANCHES.items():
    if branch=='angles':ANGLES[1:1]=stages
    elif branch=='right':
        RIGHT[2:2]=[stages[0]]
        RIGHT.insert(RIGHT.index(('10.2.3.sin_ratio','Синус острого угла'))+1,stages[1])
        RIGHT.append(stages[2])
    elif branch=='segments':SEGMENTS[1:1]=stages
    else:BRANCHES[branch]=stages
# Topic shortcuts follow the same easy-to-hard order as the guided route.
RIGHT[:]=[RIGHT[i] for i in (2,0,1,6,7,3,4,5)]
SEGMENTS[1],SEGMENTS[2]=SEGMENTS[2],SEGMENTS[1]
BRANCH_TITLES.update(EXTRA_TITLES)
TITLES=dict(sum(BRANCHES.values(),[]))


def fmt(v):return sp.latex(sp.sympify(v))
def label(v):return str(v).replace('sqrt(3)','√3').replace('sqrt(2)','√2').replace('*','')

def figure(points=None,segments=None,measures=(),angles=(),right=(),equal=(),circle=None):
    return dict(type='triangle_practice',points=points or {'A':[0,0],'B':[8,0],'C':[3,5]},
        segments=segments or [['A','B'],['B','C'],['C','A']],measures=list(measures),angles=list(angles),
        right_angles=list(right),equal_sides=list(equal),circle=circle,
        description='Чертёж к задаче о треугольнике. Данные отмечены у соответствующих сторон и вершин. Ответ вычисляй по условию.')


def angle_figure(a,b,known):
    c=180-a-b;length=8;scale=length*math.sin(math.radians(b))/math.sin(math.radians(c))
    return figure({'A':[0,0],'B':[length,0],'C':[scale*math.cos(math.radians(a)),scale*math.sin(math.radians(a))]},
                   angles=[dict(vertex=v,label=str(val)+'°') for v,val in known.items()])


def right_figure(u,v,measures=(),angle=None,circle=False):
    points={'A':[0,0],'B':[float(u),float(v)],'C':[float(u),0]}
    circ={'center':[float(u)/2,float(v)/2],'radius':math.hypot(float(u),float(v))/2} if circle else None
    return figure(points,measures=measures,right=[dict(vertex='C',from_='A',to='B')],angles=[dict(vertex=angle,label='∠'+angle)] if angle else [],circle=circ)


def cartesian(points,segments):
    xs=[p[0] for p in points.values()];ys=[p[1] for p in points.values()]
    xmin=min(0,min(xs))-2;ymin=min(0,min(ys))-2
    span=max(max(0,max(xs))+2-xmin,max(0,max(ys))+2-ymin)
    return dict(type='cartesian',x_range=[xmin,xmin+span],y_range=[ymin,ymin+span],grid=True,square=True,
        description='Вершины треугольника на координатной плоскости. Одна клетка — единица.',
        elements=[dict(kind='point',x=float(p[0]),y=float(p[1]),label=name) for name,p in points.items()]+[dict(kind='polyline',points=[points[a],points[b]]) for a,b in segments])


def legs(i,level):
    triples=[(3,4,5),(5,12,13),(8,15,17),(7,24,25),(20,21,29),(12,35,37),(9,40,41),(28,45,53)]
    u,v,h=triples[i%4+(4 if i>=12 else 0)]
    scale=sp.Rational(i//4+level,2 if level==3 else 1)
    return u*scale,v*scale,h*scale


def add_variants(cards):
    for c in cards.values():c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=15]
    def add(branch,sid,level,i,text,value,plan,family,graph,spec):
        save(branch,sid,level,i,text,value,plan,family,graph,spec)
        if level==1 and i<8:
            other,answer,diagram,step=alternative(family,spec,graph,i)
            save(branch,sid,level,24+i,other,answer,['Сопоставь данные из условия с обозначениями на рисунке.',step,'Выполни вычисление и проверь, что ответ относится к искомой величине.'],
                 'foundation:'+family,diagram,{'source_family':family,**spec})

    def save(branch,sid,level,i,text,value,plan,family,graph,spec):
        sub='.'.join(sid.split('.')[:3]);ident=f'kb:{sub}:P15-{sid.rsplit(".",1)[-1]}-{level}-{i:02}'
        text,plan,graph=vary_layout(level,i,text,plan,graph)
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic=BRANCH_TITLES[branch],subtopic=TITLES[sid],subtopic_id=sub,
            skill_id=sid,skill=TITLES[sid],difficulty=level,statement=text,answer=str(sp.simplify(value)),solution='; '.join(plan)+f' Ответ: {value}.',
            requires_solution=False,requires_graph=False,graph_spec=graph,workspace_type='short',answer_type='number',oge_task_numbers=[15],practice_revision=REVISION,
            triangle_practice=True,triangle_branch=branch,triangle_family=family,triangle_variant_group=i//12,triangle_layout_index=i%12,triangle_plan=plan,triangle_spec=spec,
            unit_help='Ответ дай числом без единиц измерения. Дроби и корни записывай точно, например 3/5 или 2√3. Не округляй, если этого не просит условие.')
    for level in (1,2,3):
        for i in range(24):
            a=25+3*i+level if i<12 else 25+2*i+level;b=40+2*i if i<12 else 40+i;c=180-a-b
            if level==1:
                text=f'В треугольнике ABC угол A равен {a}°, угол B равен {b}°. Найди угол C.';value=c;family='angle_sum'
            elif level==2:
                a=35+i%12;b=2*a;c=180-a-b
                text=f'В треугольнике ABC угол A равен {a}°, а угол B вдвое больше угла A. Найди угол C.';value=c;family='angle_double'
            else:
                x=20+i;a=x;b=x+10;c=2*x
                text=f'Углы треугольника относятся как ${a}:{b}:{c}$. Найди наибольший угол.';value=sp.Rational(c*180,a+b+c);family='angle_ratio'
                # Match the shape to the actual angle ratios.
                a=float(sp.Rational(a*180,a+b+c));b=float(sp.Rational(b*180,x+(x+10)+2*x));c=180-a-b
            plan=['Сумма внутренних углов треугольника равна 180°.','Если угол задан через другой угол или отношение, сначала запиши это условие. При отношении раздели 180° на сумму частей и умножь на нужную часть.','Вычти известные углы из 180° или вычисли нужную долю.']
            target='C' if level<3 else 'max'
            known={'A':a,'B':b} if level==1 else {'A':a} if level==2 else {}
            if i>=12:
                if level==1:
                    text=f'В треугольнике ABC сумма углов A и B равна {a+b}°. Найди угол C.';known={}
                elif level==2:
                    a=25+i;b=a+13;c=180-a-b
                    text=f'В треугольнике ABC угол A равен {a}°, а угол B на 13° больше. Найди угол C.';value=c;known={'A':a}
                else:
                    text=f'Углы треугольника ABC относятся как ${x}:{x+10}:{2*x}$. Найди наименьший угол.';value=sp.Rational(x*180,4*x+10);target='A'
            add('angles','10.2.1.s1',level,i,text,value,plan,family,angle_figure(a,b,known),{'angles':[a,b,c],'target':target})
            vertex=40+4*i;base=(180-vertex)/2
            if level==1:text=f'В треугольнике ABC стороны AB и AC равны, угол A равен {vertex}°. Найди угол B.';value=sp.Rational(180-vertex,2);target='B'
            elif level==2:
                base=30+i;vertex=180-2*base;text=f'В треугольнике ABC стороны AB и AC равны, угол B равен {int(base)}°. Найди угол A.';value=vertex;target='A'
            else:
                vertex=50+2*i;base=(180-vertex)/2;text=f'В равнобедренном треугольнике ABC с AB = AC внешний угол при A равен {180-vertex}°. Найди угол C.';value=sp.Rational(180-vertex,2);target='C'
            if i>=12 and level==1:
                text=f'В равнобедренном треугольнике ABC с основанием BC сумма углов B и C равна {180-vertex}°. Найди угол B.'
            if i>=12 and level==2:
                text=f'В равнобедренном треугольнике ABC с основанием BC угол C равен {int(base)}°. Найди угол между боковыми сторонами.'
            known=({'A':vertex} if i<12 else {}) if level==1 else ({'B' if i<12 else 'C':base} if level==2 else {})
            fig=angle_figure(vertex,base,known)
            fig['equal_sides']=[['A','B'],['A','C']]
            plan=['Стороны AB и AC отмечены одинаковыми штрихами. Напротив них лежат углы C и B, поэтому эти углы равны.']
            if level==1:
                if i<12:
                    plan.append('Вычти угол A из 180°, чтобы найти сумму углов B и C.')
                plan.append('Раздели сумму углов B и C пополам.')
            elif level==2:
                plan.append('По известному углу при основании найди второй равный ему угол. Вычти оба из 180°.')
            else:
                ax,ay=fig['points']['A']
                bx,by=fig['points']['B']
                fig['points']['D']=[ax+(ax-bx)*0.6,ay+(ay-by)*0.6]
                fig['segments'].append(['A','D'])
                fig['angles'].append(dict(vertex='A',from_='C',to='D',label=f'{180-vertex}°'))
                plan.extend(['Вычти внешний угол из 180°, чтобы найти внутренний угол A.',
                             'Вычти угол A из 180°. Раздели сумму углов B и C пополам.'])
            add('angles','10.2.1.s3',level,i,text,value,plan,'isosceles',fig,{'angles':[vertex,base,base],'target':target})
            a=30+i;b=45+i;ext=a+b
            if level==1:text=f'Внутренний угол A треугольника ABC равен {a}°. Найди смежный с ним внешний угол.';value=180-a;fig=angle_figure(a,b,{'A':a})
            elif level==2:text=f'В треугольнике ABC углы A и B равны {a}° и {b}°. Найди внешний угол при C.';value=ext;fig=angle_figure(a,b,{'A':a,'B':b})
            else:text=f'Внешний угол при C равен {ext}°, угол A равен {a}°. Найди угол B.';value=b;fig=angle_figure(a,b,{'A':a})
            # Continue a side beyond the vertex of the exterior angle.
            v='A' if level==1 else 'C';other='B';p=fig['points'][v];q=fig['points'][other];fig['points']['D']=[p[0]+(p[0]-q[0])*.35,p[1]+(p[1]-q[1])*.35];fig['segments'].append([v,'D'])
            ray=next(k for k in 'ABC' if k not in (v,other))
            fig['angles'].append(dict(vertex=v,from_=ray,to='D',label=f'{ext}°' if level==3 else '?'))
            add('angles','10.2.1.s2',level,i,text,value,['Внешний угол смежен с внутренним: их сумма 180°.','Он также равен сумме двух внутренних углов, не смежных с ним. Выбери связь по данным задачи.','Не складывай внешний угол со всеми тремя внутренними.'],'exterior',fig,{'level':level,'a':a,'b':b})
            a=32+i+level;foot=3.06+(i%5)*.15;points={'A':[0,0],'B':[4,0],'C':[foot,foot*math.tan(math.radians(a))],'H':[foot,0]}
            text=f'В остроугольном треугольнике ABC проведена высота CH. Угол A равен {a}°. Найди угол ACH.';graph=figure(points,segments=[['A','B'],['B','C'],['C','A'],['C','H']],angles=[dict(vertex='A',label=f'{a}°')],right=[dict(vertex='H',from_='A',to='C')]);family='altitude_angle'
            if i>=12:
                text=f'В остроугольном треугольнике ABC проведена высота CH. Угол ACH равен {a}°. Найди угол A.'
                aa=90-a;points['C'][1]=foot*math.tan(math.radians(aa))
                graph['angles']=[dict(vertex='C',from_='A',to='H',label=f'{a}°')]
            add('angles','10.2.1.s4',level,i,text,90-a,['Найди прямой угол: высота перпендикулярна стороне или в условии дан прямоугольный треугольник.','Два острых угла этого прямоугольного треугольника в сумме дают 90°.','Вычти известный острый угол из 90°.'],family,graph,{'angle':a})
            # Exact Pythagorean triples, scaled rationally on higher levels.
            u,v,h=legs(i,level)
            measures=lambda *items:[dict(from_=a,to=b,label=label(c)) for a,b,c in items]
            hyp_question=rf'В треугольнике ABC угол C равен 90°, $AC={fmt(u)}$, $BC={fmt(v)}$. Найди AB.'
            if i>=12:
                hyp_question=rf'Катет прямоугольного треугольника равен ${fmt(u)}$, второй катет на ${fmt(v-u)}$ длиннее. Найди гипотенузу.'
            add('right','10.2.3.s3',level,i,hyp_question,h,
                ['Гипотенуза лежит напротив прямого угла. Если катет задан через разность, сначала найди его длину.','По теореме Пифагора сложи квадраты катетов.','Извлеки неотрицательный квадратный корень из суммы.'],'hypotenuse',right_figure(u,v,measures(('A','C',u),('B','C',v)) if i<12 else measures(('A','C',u))),{'u':str(u),'v':str(v)})
            leg_question=rf'В треугольнике ABC угол C равен 90°, $AB={fmt(h)}$, $AC={fmt(u)}$. Найди BC.'
            if i>=12:
                leg_question=rf'В треугольнике ABC угол C прямой. Гипотенуза AB равна ${fmt(h)}$, а катет AC на ${fmt(h-u)}$ короче неё. Найди BC.'
            add('right','10.2.3.s2',level,i,leg_question,v,
                ['AB — гипотенуза. Если катет задан через разность, сначала найди его длину. Из квадрата гипотенузы вычти квадрат известного катета.','Получишь квадрат неизвестного катета.','Извлеки неотрицательный квадратный корень.'],'leg',right_figure(u,v,measures(('A','B',h),('A','C',u)) if i<12 else measures(('A','B',h))),{'h':str(h),'u':str(u)})
            if level==1:
                text=rf'В треугольнике ABC угол C равен 90°, $AB={fmt(h)}$, $BC={fmt(v)}$. Найди $\sin A$.';value=v/h;given=measures(('A','B',h),('B','C',v));target='ratio'
            elif level==2:
                text=rf'В треугольнике ABC угол C равен 90°, $AB={fmt(h)}$, $\sin A={fmt(v/h)}$. Найди BC.';value=v;given=measures(('A','B',h));target='opposite'
            else:
                text=rf'В треугольнике ABC угол C равен 90°, $AC={fmt(u)}$, $\sin B={fmt(u/h)}$. Найди AB.';value=h;given=measures(('A','C',u));target='hypotenuse'
            add('right','10.2.3.sin_ratio',level,i,text,value,['Определи, относительно какого угла берётся синус. Найди противолежащий ему катет и гипотенузу.','Синус — противолежащий катет, делённый на гипотенузу.','Для катета умножь гипотенузу на синус, для гипотенузы раздели противолежащий катет на синус.'],'sine',right_figure(u,v,given,angle='B' if level==3 else 'A'),{'u':str(u),'v':str(v),'h':str(h),'target':target})
            if level==1:text=rf'В треугольнике ABC угол C равен 90°, $AC={fmt(u)}$, $BC={fmt(v)}$. Найди $\operatorname{{tg}} A$.';value=v/u;given=measures(('A','C',u),('B','C',v));target='ratio'
            elif level==2:text=rf'В треугольнике ABC угол C равен 90°, $AC={fmt(u)}$, $\operatorname{{tg}} A={fmt(v/u)}$. Найди BC.';value=v;given=measures(('A','C',u));target='opposite'
            else:text=rf'В треугольнике ABC угол C равен 90°, $AC={fmt(u)}$, $\operatorname{{tg}} B={fmt(u/v)}$. Найди BC.';value=v;given=measures(('A','C',u));target='adjacent'
            add('right','10.2.3.tan_ratio',level,i,text,value,['Выдели данный острый угол. Определи противолежащий и прилежащий катеты.','Тангенс — отношение противолежащего катета к прилежащему. Гипотенуза в это отношение не входит.','Подставь данные и найди неизвестное отношение или сторону.'],'tangent',right_figure(u,v,given,angle='B' if level==3 else 'A'),{'u':str(u),'v':str(v),'target':target})
            if level==1:text=rf'Гипотенуза прямоугольного треугольника ABC равна ${fmt(h)}$, угол C прямой. Найди радиус описанной окружности.';value=h/2;given=measures(('A','B',h));target='radius'
            elif level==2:text=rf'В прямоугольном треугольнике ABC угол C прямой, $AC={fmt(u)}$, $BC={fmt(v)}$. Найди радиус описанной окружности.';value=h/2;given=measures(('A','C',u),('B','C',v));target='radius_from_legs'
            else:text=rf'Радиус описанной окружности прямоугольного треугольника ABC равен ${fmt(h/2)}$, угол C прямой. Найди гипотенузу AB.';value=h;given=[];target='hypotenuse'
            add('right','10.2.3.circumradius',level,i,text,value,['Центр описанной окружности прямоугольного треугольника — середина гипотенузы.','Радиус равен половине гипотенузы. Если даны катеты, сначала найди гипотенузу по Пифагору.','Если известен радиус и нужна гипотенуза, удвой радиус.'],'right_radius',right_figure(u,v,given,circle=True),{'u':str(u),'v':str(v),'h':str(h),'target':target})
            # Median and midline have different definitions and diagrams.
            n=6+i+level;points={'A':[0,0],'B':[8,0],'C':[3,5],'M':[4,0]};segments=[['A','B'],['B','C'],['C','A'],['C','M']]
            if level==1:text=f'В треугольнике ABC медиана CM проведена к стороне AB, AB = {2*n}. Найди AM.';value=n;target='half'
            elif level==2:text=f'В треугольнике ABC CM — медиана, AM = {n}. Найди AB.';value=2*n;target='whole'
            else:text=f'В треугольнике ABC CM — медиана, AM = 2x + {n}, MB = 3x. Найди AB.';value=6*n;target='parameter'
            if i>=12 and level==1:
                text=f'Точка M лежит на стороне AB треугольника ABC. Отрезок CM делит сторону AB длины {2*n} на две равные части. Найди MB.'
            if i>=12 and level==2:
                text=f'Медиана CM делит сторону AB пополам. Расстояние от M до B равно {n}. Найди длину стороны AB.'
            if i>=12 and level==3:
                text=f'CM — медиана треугольника ABC. AM = 3x, MB = 2x + {n}. Найди сумму AM и MB.'
            add('segments','10.2.6.median',level,i,text,value,['Медиана соединяет вершину с серединой противоположной стороны. Поэтому AM = MB.','Половина стороны равна всей стороне, делённой на два; вся сторона — сумме двух равных частей.','Если части записаны через x, приравняй их, найди x и затем обе части.'],'median',figure(points,segments,equal=[['A','M'],['M','B']]),{'n':n,'target':target})
            points={'A':[0,0],'B':[8,0],'C':[3,5],'K':[1.5,2.5],'L':[5.5,2.5]};segments=[['A','B'],['B','C'],['C','A'],['K','L']]
            text=f'Точки K и L — середины AC и BC треугольника ABC. '+(f'AB = {2*n}. Найди KL.' if level==1 else f'KL = {n}. Найди AB.' if level==2 else f'KL = x + {n}, AB = 4x. Найди AB.')
            value=n if level==1 else 2*n if level==2 else 4*n
            if i>=12:
                text='KL — средняя линия треугольника ABC, параллельная AB. '+(
                    f'Периметр ABC равен {5*n}, сумма AC и BC равна {3*n}. Найди KL.' if level==1 else
                    f'KL = {n}. Найди длину параллельной ей стороны.' if level==2 else
                    f'AB = 4x, KL = x + {n}. Найди длину стороны, параллельной KL.')
            add('segments','10.2.4.midline',level,i,text,value,['Отрезок между серединами двух сторон — средняя линия. Он параллелен третьей стороне.','Средняя линия равна половине третьей стороны. Если даны периметр и сумма двух сторон, найди третью вычитанием.','Запиши KL = AB : 2. Если есть x, сначала реши полученное уравнение.'],'midline',figure(points,segments,equal=[['A','K'],['K','C'],['B','L'],['L','C']]),{'n':n,'target':level})
            k=3+i+level;side=2*k if level==1 else 2*k*sp.sqrt(3);height=sp.simplify(side*sp.sqrt(3)/2)
            line=['высоту','медиану','биссектрису'][i%3]
            if level<3:text=rf'Сторона равностороннего треугольника ABC равна ${fmt(side)}$. Найди {line}, проведённую из C.';value=height;target='height'
            else:text=rf'В равностороннем треугольнике ABC медиана CM равна ${fmt(height)}$. Найди сторону AB.';value=side;target='side'
            fig=figure({'A':[0,0],'B':[8,0],'C':[4,4*math.sqrt(3)],'M':[4,0]},[['A','B'],['B','C'],['C','A'],['C','M']],right=[dict(vertex='M',from_='A',to='C')],equal=[['A','B'],['B','C'],['C','A']])
            if i>=12 and level<3:
                text=rf'Периметр равностороннего треугольника ABC равен ${fmt(3*side)}$. Найди {line}, проведённую из C.'
            add('segments','10.2.6.equilateral_height',level,i,text,value,['В равностороннем треугольнике высота, медиана и биссектриса из одной вершины совпадают.','Если дан периметр, раздели его на три, чтобы найти сторону. Высота делит треугольник на два прямоугольных. Она равна стороне, умноженной на корень из трёх и делённой на два.','Для обратной задачи вырази сторону через высоту. Корни сохрани точно.'],'equilateral_height',fig,{'side':str(side),'height':str(height),'target':target})
            radius=side/sp.sqrt(3);text=(rf'Сторона равностороннего треугольника ABC равна ${fmt(side)}$. Найди радиус описанной окружности.' if level!=2 else rf'Радиус окружности, описанной около равностороннего треугольника ABC, равен ${fmt(radius)}$. Найди сторону AB.')
            fig=figure({'A':[-4,0],'B':[4,0],'C':[0,4*math.sqrt(3)]},equal=[['A','B'],['B','C'],['C','A']],circle={'center':[0,4/math.sqrt(3)],'radius':8/math.sqrt(3)})
            if i>=12 and level!=2:
                text=rf'Периметр равностороннего треугольника ABC равен ${fmt(3*side)}$. Найди радиус описанной окружности.'
            add('segments','10.2.6.equilateral_radius',level,i,text,radius if level!=2 else side,['В равностороннем треугольнике центр описанной окружности лежит на высоте.','Если дан периметр, раздели его на три. Радиус описанной окружности равен двум третям высоты, то есть стороне, делённой на корень из трёх.','Если нужен размер стороны, умножь радиус на корень из трёх. Не путай описанную и вписанную окружности.'],'equilateral_radius',fig,{'side':str(side),'target':'side' if level==2 else 'radius'})
            theta=30 if level==1 else (45 if i%2 else 60) if level==2 else [120,135,150][i%3];r=5+i;sn=sp.sin(sp.pi*theta/180);opposite=2*r*sn
            if level<3:text=rf'В треугольнике ABC угол C равен {theta}°, сторона AB равна ${fmt(opposite)}$. Найди радиус описанной окружности.';value=r;target='radius'
            else:text=rf'В треугольнике ABC угол C равен {theta}°, радиус описанной окружности равен {r}. Найди сторону AB.';value=opposite;target='side'
            hh=4/math.tan(math.radians(theta/2));oy=(hh*hh-16)/(2*hh)
            fig=figure({'A':[-4,0],'B':[4,0],'C':[0,hh]},angles=[dict(vertex='C',label=f'{theta}°')],circle={'center':[0,oy],'radius':math.hypot(4,oy)})
            add('segments','10.2.6.sines_radius',level,i,text,value,['Сторона AB лежит напротив угла C. Используй расширенную теорему синусов.','Сторона, делённая на синус противолежащего угла, равна диаметру описанной окружности.','Вырази радиус или сторону. Для тупого угла используй синус смежного острого угла.'],'sines_radius',fig,{'angle':theta,'radius':r,'side':str(opposite),'target':target})
            # Coordinates are actual metric coordinates; no shape inferred by eye.
            ax=-3+i%4;ay=-2+i//4;dx=3+level+i%3;dy=0 if level==1 else 4+i%4
            if i>=12:
                dx,dy=[(0,dx),(dx,-(dy+2)),(-dx,dy+2),(dy+2,dx)][i%4]
            cx0,cy0=ax-1,ay+dy+3
            if dx*(cy0-ay)==dy*(cx0-ax):cx0,cy0=ax-dy,ay+dx
            points={'A':[ax,ay],'B':[ax+dx,ay+dy],'C':[cx0,cy0]};dist=sp.sqrt(dx*dx+dy*dy)
            text=rf'Вершины треугольника: $A({ax};{ay})$, $B({ax+dx};{ay+dy})$, $C({cx0};{cy0})$. Найди длину AB.'
            add('coordinates','10.5.1.s1',level,i,text,dist,['Вычти координаты концов отрезка: отдельно по x и по y.','Если отрезок горизонтальный или вертикальный, возьми модуль разности соответствующих координат.','В общем случае сложи квадраты разностей и извлеки неотрицательный корень.'],'coordinate_distance',cartesian(points,[['A','B'],['B','C'],['C','A']]),{'points':points,'target':'AB'})
            points2={**points,'K':[(points['A'][0]+points['C'][0])/2,(points['A'][1]+points['C'][1])/2],'L':[(points['B'][0]+points['C'][0])/2,(points['B'][1]+points['C'][1])/2]}
            add('coordinates','10.5.1.midline',level,i,rf'Даны $A({ax};{ay})$, $B({ax+dx};{ay+dy})$, $C({cx0};{cy0})$. K и L — середины AC и BC. Найди KL.',dist/2,
                ['KL — средняя линия, параллельная AB.','Найди длину AB по координатам.','Раздели эту длину на два. Координаты K и L вычислять необязательно.'],'coordinate_midline',cartesian(points2,[['A','B'],['B','C'],['C','A'],['K','L']]),{'points':points,'target':'midline'})
            cx=ax+2;cy=ay+4+level
            if dx*(cy-ay)==dy*(cx-ax):cy+=1
            points3={'A':[ax,ay],'B':[ax+dx,ay+dy],'C':[cx,cy]};mx=sp.Rational(ax+dx+cx,2);my=sp.Rational(ay+dy+cy,2);med=sp.sqrt((mx-ax)**2+(my-ay)**2)
            drawn={**points3,'M':[float(mx),float(my)]}
            add('coordinates','10.5.1.median',level,i,rf'Даны $A({ax};{ay})$, $B({ax+dx};{ay+dy})$, $C({cx};{cy})$. AM — медиана. Найди её длину.',med,
                ['Медиана идёт из A к середине BC. Найди M: усредни координаты B и C по каждой оси.','Найди разности координат M и A.','Длину AM вычисли по формуле расстояния между точками.'],'coordinate_median',cartesian(drawn,[['A','B'],['B','C'],['C','A'],['A','M']]),{'points':points3,'target':'median'})

    from .triangle_extra_practice import add_variants as add_extra
    add_extra(add)


def check(card,answer,solution=''):
    try:
        value,_=parse(answer);expected,_=parse(card['answer'])
        correct=not value.free_symbols and value.is_real is True and equivalent(value,expected)
    except (ValueError,TypeError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    from .practice_hint_steps import first_error
    if correct and first_error(solution)[0]:return dict(correct=False,assessment='partial',verdict='Ответ верный, но в записи решения есть ошибка.')
    return dict(correct=bool(correct),assessment='correct' if correct else 'incorrect',verdict='Верно!' if correct else 'Пока неверно. Проверь выбранное свойство и вычисления.')


def rank(card,previous,pool):
    recent=[c for c in previous[-6:] if c.get('triangle_practice')]
    same=[c for c in recent if c['skill_id']==card['skill_id'] and c['difficulty']==card['difficulty']]
    group=card['triangle_variant_group']
    starter=(group!=0) if not same and card['difficulty']==1 else 0
    return (
        starter,
        sum(c['triangle_variant_group']==group for c in same[-3:]),
        sum(c['answer']==card['answer'] for c in recent),
        sum(c['triangle_layout_index']==card['triangle_layout_index'] for c in recent[-3:]),
        group==1 if card['difficulty']==1 and same else 0,
    )
