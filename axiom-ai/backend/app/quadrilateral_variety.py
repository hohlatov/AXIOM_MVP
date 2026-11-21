"""New question forms for all twelve quadrilateral skills."""
import math

import sympy as sp


def make(q,sid,level,i):
    n=3+i//2+3*(level-1)
    mode=i%2
    a,b,h=n+3,2*n+7,n+1
    p=q.par(a,b,60)
    seg=q.QUAD
    marks=[];angles=[];right=[]
    M=lambda x,y,value:(x,y,q.dec(value))
    if sid=='10.3.1.s1':
        x=37+3*n
        p=q.par(a,b,x)
        if not mode:
            text=f'Угол BAD параллелограмма ABCD равен {x}°. Найди противоположный угол BCD.'
            value=x;angles=[('A','B','D',q.deg(x))]
        else:
            text=f'Сумма двух тупых углов параллелограмма равна {2*(180-x)}°. Найди острый угол.'
            value=x
        plan=['Противоположные углы параллелограмма равны.','Соседние углы в сумме дают 180°.']
    elif sid=='10.3.1.s2':
        u,w=n+3,n+6
        p={'A':(-u,0),'B':(w/2,w*math.sqrt(3)/2),'C':(u,0),'D':(-w/2,-w*math.sqrt(3)/2),'O':(0,0)}
        seg=seg+[('A','C'),('B','D')]
        if not mode:
            text=f'Диагонали параллелограмма ABCD пересекаются в O. Отрезок AO равен {u}. Найди всю диагональ AC.'
            value=2*u;marks=[M('A','O',u)]
        else:
            text=f'Диагонали AC и BD параллелограмма ABCD пересекаются в O. AC = {2*u}, BO = {w}. Найди сумму диагоналей.'
            value=2*(u+w);marks=[M('A','C',2*u),M('B','O',w)]
        plan=['Точка пересечения делит каждую диагональ пополам.','Удвой известную половину; при необходимости сложи диагонали.']
    elif sid=='10.3.1.s3':
        if not mode:
            text=f'Соседние стороны параллелограмма равны {a} и {b}. Найди периметр.'
            value=2*(a+b);marks=[M('A','B',a),M('A','D',b)]
        else:
            text=f'Периметр параллелограмма равен {2*(a+b)}, а сторона CD равна {a}. Найди сумму сторон AD и BC.'
            value=2*b;marks=[M('C','D',a)]
        plan=['Противоположные стороны равны.','Периметр — удвоенная сумма двух соседних сторон.']
    elif sid=='10.3.1.s4':
        p=q.par(a,b,90);seg=seg+[('A','B')];right=[('A','B','D')]
        if not mode:
            text=f'Площадь параллелограмма ABCD равна {a*b}, а высота к AD равна {a}. Найди AD.'
            value=b;marks=[M('A','B',a)]
        else:
            text=f'Сторона AD параллелограмма ABCD равна {b}, а его площадь равна {a*b}. Найди высоту к AD.'
            value=a;marks=[M('A','D',b)]
        # Draw a slanted parallelogram with the same base and altitude.
        p={'A':(0,0),'B':(2,a),'C':(b+2,a),'D':(b,0),'H':(2,0)}
        seg=q.QUAD+[('B','H')];right=[('H','B','D')]
        if not mode:marks=[M('B','H',a)]
        plan=['Площадь равна произведению основания на высоту к нему.','Раздели площадь на известную величину.']
    elif sid=='10.3.2.s2':
        u,w=n+2,n+5
        p={'A':(-u,0),'B':(0,w),'C':(u,0),'D':(0,-w),'O':(0,0)}
        seg=seg+[('A','C'),('B','D')];right=[('O','A','B')]
        if not mode:
            text=f'Диагонали ромба ABCD пересекаются в O. AO = {u}, BO = {w}. Найди площадь ромба.'
            value=2*u*w;marks=[M('A','O',u),M('B','O',w)]
        else:
            text=f'Площадь ромба равна {2*u*w}, одна диагональ равна {2*u}. Найди вторую диагональ.'
            value=2*w;marks=[M('A','C',2*u)]
        plan=['Диагонали ромба делятся пополам.','Площадь равна половине произведения полных диагоналей.']
    elif sid=='10.3.2.s4':
        x=32+4*n
        p=q.par(a,a,x);seg=seg+[('A','C')]
        if not mode:
            text=f'В ромбе ABCD угол CAD равен {x//2}°. Найди полный угол BAD.'
            value=x;angles=[('A','C','D',q.deg(x//2))]
        else:
            text=f'Диагональ AC ромба ABCD образует со стороной AD угол {x//2}°. Найди соседний угол ABC.'
            value=180-x;angles=[('A','C','D',q.deg(x//2))]
        plan=['Диагональ ромба делит угол пополам.','Соседние углы ромба в сумме дают 180°.']
    elif sid=='10.3.2.rect':
        p=q.rect(b,a,True);seg=seg+[('A','C'),('B','D')]
        if not mode:
            p=q.rect(4*n,3*n,True)
            text=f'Диагонали прямоугольника ABCD пересекаются в O. AO = {sp.Rational(5*n,2)}. Найди BD.'
            value=5*n;marks=[M('A','O',sp.Rational(5*n,2))]
        else:
            text=f'Площадь прямоугольника ABCD равна {a*b}, сторона AB равна {a}. Найди периметр.'
            value=2*(a+b);marks=[M('A','B',a)];seg=q.QUAD;p.pop('O')
        plan=['Диагонали прямоугольника равны и делятся пополам.','Если дана площадь, раздели её на известную сторону, затем удвой сумму сторон.']
    elif sid=='10.3.2.s3':
        p=q.rect(a,a)
        if not mode:
            text=f'Периметр квадрата равен {4*a}. Найди его площадь.'
            value=a*a
        else:
            text=rf'Сторона квадрата равна ${a}\sqrt{{2}}$. Найди площадь квадрата.'
            value=2*a*a;p=q.rect(a*sp.sqrt(2),a*sp.sqrt(2));marks=[('A','D',f'{a}√2')]
        plan=['Все стороны квадрата равны: периметр раздели на четыре, если нужно найти сторону.','Площадь равна квадрату стороны.']
    elif sid=='10.3.3.s1':
        x=42+2*n
        off=h/math.tan(math.radians(x))
        p=q.trap(b,off,b-off,h)
        if not mode:
            text=f'В равнобедренной трапеции ABCD основания AD и BC. Угол BAD равен {x}°. Найди угол ADC.'
            value=x;angles=[('A','B','D',q.deg(x))]
        else:
            text=f'В равнобедренной трапеции ABCD с основаниями AD и BC угол BAD равен {x}°. Найди разность большего и меньшего углов.'
            value=180-2*x;angles=[('A','B','D',q.deg(x))]
        plan=['В равнобедренной трапеции углы при одном основании равны.','Углы при боковой стороне дополняют друг друга до 180°.']
    elif sid=='10.3.3.s2':
        m=sp.Rational(a+b,2)
        if not mode:
            text=f'Средняя линия трапеции равна {q.dec(m)}. Найди сумму её оснований.'
            value=a+b;marks=[M('M','N',m)]
        else:
            text=f'Средняя линия трапеции равна {q.dec(m)}, большее основание равно {b}. Найди меньшее основание.'
            value=a;marks=[M('M','N',m),M('A','D',b)]
        return text,value,q.midline_figure(b,a,marks),['Средняя линия равна половине суммы оснований.','Удвой среднюю линию, чтобы найти сумму; для неизвестного основания вычти известное.']
    elif sid=='10.3.3.s3':
        m=sp.Rational(a+b,2);area=m*h
        if not mode:
            text=f'Средняя линия трапеции равна {q.dec(m)}, высота равна {h}. Найди площадь.'
            value=area;marks=[M('M','N',m)]
        else:
            text=f'Площадь трапеции равна {q.dec(area)}, её высота равна {h}. Найди среднюю линию.'
            value=m
        g=q.midline_figure(b,a,marks);p=g['points']
        # Use the same exact height for the sides and both midpoint marks.
        for name in ('B','C'):p[name][1]=h
        for name in ('M','N'):p[name][1]=h/2
        p['H']=[p['B'][0],0];g['segments'].append(['B','H'])
        g['right_angles']=[dict(vertex='H',from_='B',to='D')]
        g['measures'].append(dict(from_='B',to='H',label=str(h)))
        return text,value,g,['Площадь трапеции равна произведению её средней линии на высоту.','Если нужна средняя линия, раздели площадь на высоту.']
    else:
        short=2*n+6;offset=n+1;long=short+2*offset
        p=q.trap(long,offset,offset+short,h)
        p['H']=(offset,0);seg=seg+[('B','H')];right=[('H','B','D')]
        if not mode:
            text=f'Основания равнобедренной трапеции ABCD равны AD = {long} и BC = {short}. Высота BH опущена на AD. Найди AH.'
            value=offset;marks=[M('A','D',long),M('B','C',short)]
        else:
            text=f'В равнобедренной трапеции ABCD высота BH опущена на большее основание AD. AH = {offset}, BC = {short}. Найди AD.'
            value=long;marks=[M('A','H',offset),M('B','C',short)]
        plan=['Высоты из концов меньшего основания отсекают два равных крайних отрезка.','Разность оснований равна сумме этих отрезков.']
    return text,sp.sympify(value),q.figure(p,seg,angles=angles,right=right,measures=marks),plan


def extend(cards,q):
    for branch,stages in q.BRANCHES.items():
        for sid,title in stages:
            for level in (1,2,3):
                for i in range(8):
                    text,value,g,plan=make(q,sid,level,i)
                    # Preserve geometry and label correspondence while changing orientation.
                    t=math.radians((0,31,-24,107,-63,180,143,-112)[i])
                    c,s=math.cos(t),math.sin(t)
                    g['points']={k:[c*x-s*y,s*x+c*y] for k,(x,y) in g['points'].items()}
                    ident=f'kb:{sid.rsplit(".",1)[0]}:P17V-{sid.rsplit(".",1)[1]}-{level}-{i:02}'
                    cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic=q.BRANCH_TITLES[branch],
                        subtopic=title,subtopic_id=sid.rsplit('.',1)[0],skill_id=sid,skill=title,
                        difficulty=level,statement=text,answer=str(value),solution=' '.join(plan),answer_type='number',
                        requires_solution=False,requires_graph=False,graph_spec=g,workspace_type='short',
                        oge_task_numbers=[17],practice_revision=q.REVISION,geometry_number=17,geometry_branch=branch,
                        geometry_family=f'varied:{sid}:{i%2}',geometry_plan=plan,unit_help=q.UNIT_HELP)
