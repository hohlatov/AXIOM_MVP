"""Alternative entry questions, one mathematical form for every skill."""
import sympy as sp


def alternative(family, spec, graph, i):
    from .triangle_practice import angle_figure, cartesian, fmt, label, right_figure
    s=spec
    q=lambda key:sp.sympify(s[key])
    m=lambda a,b,n:dict(from_=a,to=b,label=label(n))
    arc=lambda v,n,**rays:dict(vertex=v,label=f'{n}°',**rays)
    xy=lambda p,k:f'{k}({p[k][0]}; {p[k][1]})'
    g={**graph,'measures':[],'angles':[]}
    if family=='angle_sum':
        a,b,c=s['angles']
        return f'В треугольнике ABC угол A равен {a}°. Найди сумму углов B и C.', b+c, angle_figure(a,b,{'A':a}), 'Вычти известный угол из суммы всех углов треугольника.'
    if family=='extra_acute_separate':
        a=s['angle']
        return f'В прямоугольном треугольнике ABC с прямым углом C угол A равен {a}°. Найди сумму углов B и C.',180-a,graph,'Найди второй острый угол, затем прибавь прямой угол.'
    if family=='isosceles':
        a,b,_=s['angles']
        g=angle_figure(a,b,{'C':int(b)});g['equal_sides']=graph['equal_sides']
        return f'У равнобедренного треугольника ABC основание BC. Угол C равен {int(b)}°. Найди угол B.',int(b),g,'Углы при основании равнобедренного треугольника равны.'
    if family=='exterior':
        a=s['a'];g['angles']=[arc('A',180-a,from_='C',to='D')]
        return f'В треугольнике ABC сторону BA продолжили за точку A до D. Угол CAD равен {180-a}°. Найди угол BAC.',a,g,'Внутренний и смежный с ним внешний углы дают развёрнутый угол.'
    if family=='altitude_angle':
        a=s['angle'];g['angles']=[arc('C',90-a,from_='A',to='H')]
        return f'В треугольнике ABC отрезок CH — высота к AB. Угол ACH равен {90-a}°. Найди угол CAH.',a,g,'Выдели прямоугольный треугольник ACH и используй сумму его острых углов.'
    if family=='hypotenuse':
        u,v=q('u'),q('v')
        return f'Прямоугольный участок имеет стороны {fmt(u)} м и {fmt(v)} м. Найди длину диагонали участка.',sp.sqrt(u*u+v*v),right_figure(u,v,[m('A','C',u),m('C','B',v)]),'Стороны участка — катеты, диагональ — гипотенуза.'
    if family=='leg':
        h,u=q('h'),q('u');v=sp.sqrt(h*h-u*u)
        return f'Лестница длиной {fmt(h)} м опирается на стену. Её нижний конец находится в {fmt(u)} м от стены. На какой высоте верхний конец?',v,right_figure(u,v,[m('A','B',h),m('A','C',u)]),'Стена и пол образуют прямой угол. Лестница — гипотенуза.'
    if family=='extra_leg30':
        v=q('short')
        return f'В треугольнике ABC угол C прямой, угол A равен 30°, BC = {fmt(v)}. Найди гипотенузу.',2*v,right_figure(v*sp.sqrt(3),v,[m('B','C',v)])|{'angles':[arc('A',30)]},'Гипотенуза вдвое длиннее катета напротив угла 30°.'
    if family in ('sine','extra_cosine','tangent'):
        u,v=q('u'),q('v');h=sp.sqrt(u*u+v*v)
        if family=='sine':
            term=r'\sin';ratio=v/h;given=h;answer=v;seg='AB';target='BC'
        elif family=='extra_cosine':
            term=r'\cos';ratio=u/h;given=h;answer=u;seg='AB';target='AC'
        else:
            term=r'\operatorname{tg}';ratio=v/u;given=u;answer=v;seg='AC';target='BC'
        return rf'В треугольнике ABC угол C прямой, ${term} A={fmt(ratio)}$, ${seg}={fmt(given)}$. Найди {target}.',answer,right_figure(u,v,[m(*seg,given)],angle='A'),'Запиши отношение нужных сторон для данного угла и вырази неизвестную сторону.'
    if family in ('right_radius','extra_hyp_median'):
        u,v,h=q('u'),q('v'),q('h')
        if family=='right_radius':
            return f'Радиус окружности, описанной около прямоугольного треугольника, равен {fmt(h/2)}. Найди гипотенузу.',h,right_figure(u,v,circle=True),'Гипотенуза — диаметр описанной окружности.'
        g['measures']=[m('C','M',h/2)]
        return f'В треугольнике ABC угол C прямой, CM — медиана к AB. CM = {fmt(h/2)}. Найди AB.',h,g,'Медиана из вершины прямого угла вдвое короче гипотенузы.'
    if family=='median':
        n=s['n']
        return f'CM — медиана треугольника ABC. Отрезок MB равен {n}. Найди всю сторону AB.',2*n,g,'Медиана делит сторону на два равных отрезка. Сложи их длины.'
    if family=='midline':
        n=s['n']
        return f'KL — средняя линия треугольника ABC, параллельная AB. KL = {n}. Найди AB.',2*n,g,'Сторона вдвое длиннее параллельной ей средней линии.'
    if family=='extra_bisector':
        ac,bc,ad,db=[q(k) for k in ('ac','bc','ad','db')]
        g['measures']=[m('A','C',ac),m('B','C',bc),m('A','D',ad)]
        return rf'CD — биссектриса треугольника ABC, D лежит на AB. $AC={fmt(ac)}$, $BC={fmt(bc)}$, $AD={fmt(ad)}$. Найди DB.',db,g,'Раздели отрезки противоположной стороны в том же отношении, что и прилежащие стороны.'
    if family=='equilateral_height':
        side=q('side');height=q('height')
        return rf'Высота равностороннего треугольника равна ${fmt(height)}$. Найди длину его стороны.',side,g,'Вырази сторону из формулы высоты равностороннего треугольника.'
    if family=='equilateral_radius':
        side=q('side')
        return rf'Радиус окружности, описанной около равностороннего треугольника, равен ${fmt(side/sp.sqrt(3))}$. Найди сторону.',side,g,'Вырази сторону из формулы радиуса описанной окружности.'
    if family=='sines_radius':
        theta,r,side=s['angle'],s['radius'],q('side')
        g['angles']=graph['angles']
        return f'Около треугольника ABC описана окружность радиуса {r}. Угол C равен {theta}°. Найди сторону AB.',side,g,'Умножь диаметр на синус противолежащего угла.'
    if family=='extra_triangle_inequality':
        a,b=s['a'],s['b']
        return f'Две стороны треугольника равны {a} и {b}. Найди наибольшую возможную целую длину третьей стороны.',a+b-1,graph,'Третья сторона строго меньше суммы двух известных сторон.'
    if family=='extra_congruence':
        a=34+3*i;b=57+i
        g=angle_figure(a,b,{'A':a})
        g['points'].update({k:[x+12,y] for k,(x,y) in zip('DEF',list(g['points'].values()))})
        g['segments'] += [['D','E'],['E','F'],['F','D']]
        return f'Треугольники ABC и DEF равны, вершины записаны в соответствующем порядке. Угол A равен {a}°. Найди угол D.',a,g,'Соответствующие углы равных треугольников равны.'
    if family=='extra_similarity_sides':
        k=q('k');u=q('u')
        return rf'Треугольники ABC и DEF подобны. Стороне AB соответствует DE. $AB={fmt(u)}$, $DE={fmt(u*k)}$. Найди коэффициент подобия от ABC к DEF.',k,g,'Раздели длину стороны второго треугольника на длину соответствующей стороны первого.'
    if family=='extra_similarity_areas':
        k=q('k');a=s['area']
        return rf'Треугольники ABC и DEF подобны. Коэффициент подобия от ABC к DEF равен ${fmt(k)}$, площадь ABC равна {a}. Найди площадь DEF.',a*k*k,g,'Умножь площадь первого треугольника на квадрат коэффициента подобия.'
    if family=='extra_base_height_area':
        b,h=q('base'),q('height');g['measures']=[m('C','H',h)]
        return rf'Площадь треугольника ABC равна ${fmt(b*h/2)}$, высота $CH={fmt(h)}$. Найди основание AB.',b,g,'Удвой площадь и раздели на высоту к искомому основанию.'
    if family=='extra_right_area':
        u,v=q('u'),q('v');g['measures']=[m('A','C',u)]
        return rf'Площадь прямоугольного треугольника ABC с прямым углом C равна ${fmt(u*v/2)}$, $AC={fmt(u)}$. Найди BC.',v,g,'Удвой площадь и раздели на известный катет.'
    if family=='extra_equilateral_area':
        side=q('side');area=side**2*sp.sqrt(3)/4
        return rf'Площадь равностороннего треугольника равна ${fmt(area)}$. Найди длину стороны.',side,g,'Вырази квадрат стороны из формулы площади и возьми положительный корень.'
    if family=='coordinate_distance':
        p=s['points'];a,c=p['A'],p['C']
        return f'Даны вершины {xy(p,"A")}, {xy(p,"B")}, {xy(p,"C")}. Найди длину AC.',sp.sqrt(sum((x-y)**2 for x,y in zip(a,c))),graph,'Для наклонного отрезка AC используй разности обеих координат.'
    if family=='coordinate_midline':
        p=s['points'];a,c=p['A'],p['C']
        pp={**p,'K':[(p['A'][j]+p['B'][j])/2 for j in range(2)],'L':[(p['C'][j]+p['B'][j])/2 for j in range(2)]}
        return f'Даны {xy(p,"A")}, {xy(p,"B")}, {xy(p,"C")}. KL — средняя линия, параллельная AC. Найди KL.',sp.sqrt(sum((x-y)**2 for x,y in zip(a,c)))/2,cartesian(pp,[['A','B'],['B','C'],['C','A'],['K','L']]),'Сначала найди длину AC, затем раздели её пополам.'
    if family=='coordinate_median':
        p=s['points'];a,b,c=[p[k] for k in 'ABC'];mid=[sp.Rational(a[j]+c[j],2) for j in range(2)]
        pp={**p,'M':[float(x) for x in mid]}
        return f'Даны {xy(p,"A")}, {xy(p,"B")}, {xy(p,"C")}. BM — медиана. Найди BM.',sp.sqrt(sum((x-y)**2 for x,y in zip(b,mid))),cartesian(pp,[['A','B'],['B','C'],['C','A'],['B','M']]),'Усредни координаты концов AC, затем найди расстояние от B до полученной точки.'
    if family=='extra_coordinate_area':
        p=s['points'];a,b,c=[p[k] for k in 'ABC']
        return f'У треугольника вершины {xy(p,"A")}, {xy(p,"B")}, {xy(p,"C")}. На сколько площадь прямоугольника с тем же основанием AB и той же высотой больше площади треугольника?',sp.Rational(abs((b[0]-a[0])*(c[1]-a[1])),2),graph,'По координатам найди основание и высоту. При одинаковых основании и высоте площадь треугольника равна половине площади прямоугольника.'
    raise ValueError(f'Нет варианта для {family}')
