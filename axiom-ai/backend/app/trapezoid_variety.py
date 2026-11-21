"""Trapezoid exercises with distinct geometric constructions and unknowns."""
import math

import sympy as sp


def make(q,skill,level,index):
    form=index%3
    n=4+index//3+2*(level-1)
    a,b,h=2*n+4,4*n+10,n+2
    quad=q.QUAD
    m=lambda p,r,x:(p,r,q.dec(x))
    if skill=='10.3.3.s1':
        x=42+3*n
        if form==0:
            # The extension of AB beyond B makes the angle supplementary to ABC.
            y=h/math.tan(math.radians(x))
            p=q.trap(b,y,y+a,h);p['K']=(2*y,2*h)
            g=q.figure(p,quad+[('B','K')],angles=[('B','K','C',q.deg(x))])
            return f'В трапеции ABCD основания AD и BC. Сторону AB продолжили за B до точки K. Угол KBC равен {x}°. Найди угол ABC.',180-x,g,['Углы KBC и ABC смежные.','Вычти внешний угол из 180°.']
        if form==1:
            y=h/math.tan(math.radians(x))
            p=q.trap(b,0,b-y,h)
            g=q.figure(p,quad,angles=[('D','A','C',q.deg(x))],right=[('A','B','D'),('B','A','C')])
            return f'В прямоугольной трапеции ABCD основания AD и BC, угол ADC равен {x}°. Найди угол BCD.',180-x,g,['Основания параллельны.','Углы при боковой стороне CD в сумме дают 180°.']
        y=h/math.tan(math.radians(x))
        p=q.trap(b,y,y+a,h)
        # Pick a short ray strictly inside the angle at A.
        d=math.radians(x/2);p['K']=(h/2*math.cos(d),h/2*math.sin(d))
        g=q.figure(p,quad+[('A','K')],angles=[('A','K','D',q.deg(sp.Rational(x,2)))])
        return f'В трапеции ABCD основания AD и BC. Луч AK делит угол BAD пополам. Угол KAD равен {q.dec(sp.Rational(x,2))}°. Найди угол ABC.',180-x,g,['Удвой угол KAD: AK — биссектриса.','Вычти угол BAD из 180°.']
    if skill=='10.3.3.s2':
        mid=sp.Rational(a+b,2)
        if form==0:
            return f'Меньшее основание трапеции равно {a}, а большее на {b-a} длиннее. Найди среднюю линию.',mid,q.midline_figure(b,a,[m('B','C',a)]),['Найди большее основание по разности.','Возьми полусумму оснований.']
        if form==1:
            # Isosceles trapezoid with Pythagorean legs and exact midpoint coordinates.
            b=a+6*n;leg=5*n;h=4*n;off=3*n
            p=q.trap(b,off,off+a,h)
            p.update(M=(off/2,h/2),N=((off+a+b)/2,h/2))
            g=q.figure(p,quad+[('M','N')],measures=[m('A','B',leg),m('C','D',leg)])
            return f'Периметр трапеции равен {a+b+2*leg}, обе боковые стороны имеют длину {leg}. Найди среднюю линию.',sp.Rational(a+b,2),g,['Вычти боковые стороны из периметра.','Раздели сумму оснований пополам.']
        g=q.midline_figure(b,a,[m('M','K',sp.Rational(a,2)),m('K','N',sp.Rational(b,2))],diagonal=True)
        return f'Диагональ AC пересекает среднюю линию MN трапеции ABCD в точке K. MK = {q.dec(sp.Rational(a,2))}, KN = {q.dec(sp.Rational(b,2))}. На сколько большее основание длиннее меньшего?',b-a,g,['Диагональ делит среднюю линию на половины двух оснований.','Удвой оба отрезка и найди разность оснований.']
    if skill=='10.3.3.s3':
        area=sp.Rational((a+b)*h,2)
        if form==0:
            return f'Основания трапеции равны {a} и {b}, площадь равна {q.dec(area)}. Найди высоту.',h,q.height_trap(b,a,h,[m('A','D',b),m('B','C',a)]),['Найди полусумму оснований.','Раздели площадь на полусумму оснований.']
        if form==1:
            return f'Высота трапеции равна {h}, площадь равна {q.dec(area)}, большее основание равно {b}. Найди меньшее основание.',a,q.height_trap(b,a,h,[m('A','D',b),m('B','H',h)]),['Удвой площадь и раздели на высоту.','Из суммы оснований вычти большее.']
        # On a right trapezoid, the diagonal AC gives triangles with bases AD and BC.
        p=q.trap(b,0,a,h)
        g=q.figure(p,quad+[('A','C')],measures=[m('A','D',b),m('B','C',a)])
        return f'В трапеции ABCD основания AD = {b} и BC = {a}. Площадь треугольника ABC равна {q.dec(sp.Rational(a*h,2))}. Найди площадь всей трапеции.',area,g,['Высота треугольника ABC к BC равна высоте трапеции.','Найди высоту по площади треугольника, затем вычисли площадь трапеции.']
    off=3*n;b=a+2*off;h=4*n;leg=5*n
    p=q.trap(b,off,off+a,h);p['H']=(off,0)
    if form==0:
        g=q.figure({k:v for k,v in p.items() if k!='H'},quad,measures=[m('A','D',b),m('B','C',a)])
        return f'Основания равнобедренной трапеции равны {a} и {b}, периметр равен {a+b+2*leg}. Найди боковую сторону.',leg,g,['Вычти основания из периметра.','Раздели остаток пополам: боковые стороны равны.']
    if form==1:
        g=q.figure(p,quad+[('B','H')],right=[('H','B','D')],measures=[m('A','D',b),m('B','C',a),m('A','B',leg)])
        return f'Основания равнобедренной трапеции равны {a} и {b}, боковая сторона равна {leg}. Найди высоту.',h,g,['Половина разности оснований — горизонтальный катет.','Найди высоту по теореме Пифагора: боковая сторона — гипотенуза.']
    g=q.figure(p,quad+[('B','H'),('B','D')],right=[('H','B','D')],measures=[m('A','D',b),m('B','C',a),m('B','H',h)])
    return f'В равнобедренной трапеции ABCD основания AD = {b} и BC = {a}, высота равна {h}. Найди диагональ BD.',sp.sqrt((b-off)**2+h*h),g,['Найди горизонтальную проекцию диагонали: она равна полусумме оснований.','Примени теорему Пифагора к проекции и высоте.']


def extend(cards,q):
    for sid,title in q.BRANCHES['trapezoid']:
        for level in (1,2,3):
            for i in range(12):
                text,value,g,plan=make(q,sid,level,i)
                t=math.radians((0,29,-36,104,-57,175,138,-118,67,-85,157,213)[i])
                c,s=math.cos(t),math.sin(t)
                g['points']={k:[c*x-s*y,s*x+c*y] for k,(x,y) in g['points'].items()}
                ident=f'kb:10.3.3:P17T-{sid.rsplit(".",1)[1]}-{level}-{i:02}'
                cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic=q.BRANCH_TITLES['trapezoid'],
                    subtopic=title,subtopic_id='10.3.3',skill_id=sid,skill=title,difficulty=level,statement=text,
                    answer=str(value),solution=' '.join(plan),answer_type='number',requires_solution=False,
                    requires_graph=False,graph_spec=g,workspace_type='short',oge_task_numbers=[17],
                    practice_revision=q.REVISION,geometry_number=17,geometry_branch='trapezoid',
                    geometry_family=f'trap-varied:{sid}:{i%3}',geometry_plan=plan,unit_help=q.UNIT_HELP)
