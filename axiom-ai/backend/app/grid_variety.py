"""New diagram-based forms for all seven skills in exercise 18."""
import sympy as sp

R=sp.Rational


def make(q,sid,level,i):
    f=i%3;n=2+i//3+level
    u,v=2*n,n+1
    xy=lambda **p:{k:list(x) for k,x in p.items()}
    tri,quad=q.TRI,q.QUAD
    def result(text,answer,points,segments,plan,angles=(),right=(),fill=None):
        # Square grid is preserved by reflections and quarter turns.
        def orient(p):
            x,y=p
            if (i//3)%2:x=-x
            for _ in range((i+level)%4):x,y=-y,x
            return [x,y]
        return q.GRID+' '+text,sp.sympify(answer),q.figure({k:orient(p) for k,p in points.items()},segments,angles,right,fill),plan
    if sid.endswith('.grid_length'):
        if f==0:
            p=xy(A=(0,0),B=(u,0),C=(u,v))
            return result('изображена ломаная ABC. Найди её длину.',u+v,p,[('A','B'),('B','C')],['Посчитай длину каждого звена ломаной.','Сложи длины звеньев.'])
        if f==1:
            p=xy(A=(0,0),B=(u,0),C=(0,3),D=(v,3))
            return result('изображены отрезки AB и CD. На сколько AB длиннее CD?',u-v,p,[('A','B'),('C','D')],['Посчитай клетки вдоль каждого отрезка.','Вычти меньшую длину из большей.'])
        a,b=(u,v) if level>1 else (n,n)
        p=xy(A=(0,0),B=(a,0),C=(a,b),D=(0,b))
        return result('изображён прямоугольник ABCD. Найди длину отрезка BD.',sp.sqrt(a*a+b*b),p,quad+[('B','D')],['Посчитай горизонтальное и вертикальное смещения между концами диагонали.','Найди гипотенузу по теореме Пифагора.'])
    if sid.endswith('.point_line_distance'):
        if f==0:
            p=xy(B=(0,0),C=(u,0),A=(1,v),D=(u-1,-n))
            return result('отмечены точки A и D по разные стороны от прямой BC. Найди сумму расстояний от этих точек до BC.',v+n,p,[('B','C')],['Расстояние до прямой измеряют по перпендикуляру.','Посчитай клетки от каждой точки до прямой и сложи.'])
        if f==1:
            p=xy(B=(0,0),C=(u,0),A=(u+2,v),H=(u+2,0))
            return result('точка H лежит на продолжении BC, AH перпендикулярен BC. Найди расстояние от A до прямой BC.',v,p,[('B','C'),('C','H'),('A','H')],['Перпендикуляр к прямой может попасть на продолжение отрезка.','Посчитай длину перпендикуляра AH.'],right=[('H','A','C')])
        p=xy(B=(0,0),C=(u,u),A=(n-v,n+v))
        return result('отмечена точка A и проведена прямая BC. Найди расстояние от A до BC.',v*sp.sqrt(2),p,[('B','C')],['Диагонали клетки перпендикулярны.','Проведи из A перпендикуляр к BC по другой диагонали сетки и найди его длину.'])
    if sid.endswith('.grid_midline'):
        p=xy(A=(0,0),B=(0,2*v),C=(2*u,0),M=(0,v),N=(u,v),K=(u,0))
        if f==0:
            return result('в треугольнике ABC проведена средняя линия MN. На сколько сторона AC длиннее MN?',u,p,tri+[('M','N')],['Найди длину AC по клеткам.','Средняя линия равна её половине; сравни длины.'])
        if f==1:
            return result('в треугольнике ABC проведены средние линии MN и NK. Найди сумму их длин.',u+v,p,tri+[('M','N'),('N','K')],['Найди две стороны, параллельные средним линиям.','Сложи половины длин этих сторон.'])
        p=xy(A=(0,0),B=(2,2*v),C=(2+2*n,2*v),D=(2*u,0),M=(1,v),N=(1+n+u,v))
        return result('изображена трапеция ABCD со средней линией MN. На сколько MN длиннее меньшего основания?',u-n,p,quad+[('M','N')],['Средняя линия равна полусумме оснований.','Вычти из неё меньшее основание.'])
    if sid.endswith('.grid_area'):
        if f==0:
            p=xy(A=(0,0),B=(u,0),C=(u,v),D=(0,v))
            return result('изображён прямоугольник ABCD. Найди площадь закрашенного треугольника ABD.',R(u*v,2),p,quad+[('B','D')],['Посчитай стороны прямоугольника.','Диагональ делит его на два равных треугольника.'],fill='ABD')
        if f==1:
            p=xy(A=(0,0),B=(u,0),C=(u+2,v))
            return result('изображён тупоугольный треугольник ABC. Найди его площадь.',R(u*v,2),p,tri,['Высота к AB опускается на продолжение основания.','Возьми половину произведения основания и высоты.'],fill='ABC')
        p=xy(A=(0,0),B=(2*u,0),C=(u,2*v),M=(u,0))
        return result('отрезок CM делит треугольник ABC на две части. Найди площадь закрашенного треугольника AMC.',u*v,p,tri+[('C','M')],['Найди длину AM.','Высота к AM — расстояние от C до прямой AB.'],fill='AMC')
    if sid.endswith('.grid_area_quad'):
        if f==0:
            p=xy(A=(0,0),B=(u,0),C=(u,v),D=(0,v),E=(0,n-1))
            return result('в прямоугольнике ABCD проведён отрезок BE. Найди площадь закрашенного четырёхугольника BCDE.',u*v-R(u*(n-1),2),p,quad+[('B','E')],['Вычисли площадь всего прямоугольника.','Вычти площадь треугольника ABE.'],fill='BCDE')
        if f==1:
            p=xy(A=(0,n),B=(u,0),C=(2*u,n),D=(u,n+v))
            return result('изображён четырёхугольник ABCD. Найди его площадь.',u*(n+v),p,quad+[('A','C'),('B','D')],['Диагональ AC делит фигуру на два треугольника.','Сложи их площади: основание общее, высоты разные.'],fill='ABCD')
        p=xy(A=(0,0),B=(2*u,0),C=(u,n),D=(0,2*v))
        return result('изображён вогнутый четырёхугольник ABCD. Найди площадь закрашенной фигуры.',u*(n+v),p,quad+[('A','C')],['Диагональ AC проходит внутри фигуры.','Найди площади треугольников ABC и ACD по клеткам и сложи.'],fill='ABCD')
    if sid.endswith('.grid_tangent'):
        if f==0:
            p=xy(A=(0,0),B=(u,0),C=(u,v))
            return result('изображён прямоугольный треугольник ABC. Найди тангенс угла ACB.',R(u,v),p,tri,['У угла C противолежащий катет — AB, прилежащий — BC.','Посчитай их по клеткам и раздели.'],angles=[('C','A','B','?')],right=[('B','A','C')])
        if f==1:
            p=xy(O=(0,0),A=(u,0),B=(u,n),C=(u,2*n+1))
            return result('изображены углы AOC и AOB. Найди разность их тангенсов: тангенс AOC минус тангенс AOB.',R(n+1,u),p,[('O','A'),('O','B'),('O','C'),('A','C')],['У обоих углов одинаковый прилежащий катет.','Найди два тангенса по клеткам и вычти меньший.'])
        p=xy(O=(0,0),A=(n,n),B=(n+1,-n+1))
        return result('изображён угол AOB. Найди его тангенс.',sp.Integer(n),p,[('O','A'),('O','B')],['Разложи OB на смещения вдоль OA и перпендикулярно OA.','В единицах диагонали клетки это одна и n частей: посчитай их по узлам и раздели.'],angles=[('O','A','B','?')])
    p=xy(O=(0,0),A=(u,0),B=(n,n),C=(0,v))
    if f==0:
        return result('изображён прямой угол AOC. Луч OB проходит внутри него. Найди угол BOC.',45,p,[('O','A'),('O','B'),('O','C')],['Луч OB идёт по диагонали квадратных клеток.','Он делит прямой угол на два угла по 45°.'],angles=[('O','B','C','?')])
    if f==1:
        p=xy(O=(0,0),A=(n,n),B=(-n,n))
        return result('изображён угол AOB, обе стороны которого идут по диагоналям клеток. Найди величину угла.',90,p,[('O','A'),('O','B')],['Диагонали квадрата перпендикулярны.','Лучи имеют направления двух диагоналей клетки.'],angles=[('O','A','B','?')])
    p=xy(O=(0,0),A=(u,0),B=(-n,n),C=(-v,0))
    return result('изображён развёрнутый угол AOC. Луч OB проходит внутри него. Найди разность углов AOB и BOC.',90,p,[('O','A'),('O','B'),('O','C')],['Угол между OB и ближайшей горизонталью равен 45°.','Найди второй угол из суммы 180° и вычти меньший.'])


def extend(cards,q):
    for branch,stages in q.BRANCHES.items():
        for sid,title in stages:
            for level in (1,2,3):
                for i in range(12):
                    text,value,g,plan=make(q,sid,level,i)
                    ident=f'kb:10.5.1:P18V-{sid.rsplit(".",1)[1]}-{level}-{i:02}'
                    cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic=q.BRANCH_TITLES[branch],
                        subtopic=title,subtopic_id='10.5.1',skill_id=sid,skill=title,
                        difficulty=level,statement=text,answer=str(value),solution=' '.join(plan),answer_type='number',
                        requires_solution=False,requires_graph=False,graph_spec=g,workspace_type='short',
                        oge_task_numbers=[18],practice_revision=q.REVISION,geometry_number=18,geometry_branch=branch,
                        geometry_family=f'grid-varied:{sid}:{i%3}',geometry_plan=plan,unit_help=q.UNIT_HELP)
