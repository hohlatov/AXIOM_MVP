"""Additional foundational triangle topics, each with an independent graded stage."""
import math
import sympy as sp

EXTRA_BRANCHES={
'angles':[('10.2.1.acute','Острые углы прямоугольного треугольника')],
'right':[('10.2.3.leg30','Катет напротив 30°'),('10.2.3.cos_ratio','Косинус острого угла'),('10.2.3.hyp_median','Медиана к гипотенузе')],
'segments':[('10.2.6.bisector','Теорема о биссектрисе')],
'similarity':[('10.2.2.triangle_inequality','Неравенство треугольника'),('10.2.2.s2','Равные треугольники'),('10.2.4.s2','Подобие и отношения сторон'),('10.2.4.s4','Подобие и отношения площадей')],
'area':[('10.2.5.s1','Основание и высота'),('10.2.5.s3','Площадь прямоугольного треугольника'),('10.2.5.equilateral','Площадь равностороннего треугольника'),('10.5.1.triangle_area','Площадь по координатам')]
}
EXTRA_TITLES={'similarity':'Свойства и подобие','area':'Площадь треугольника'}


def add_variants(add):
    from .triangle_practice import figure,right_figure,angle_figure,cartesian,fmt,label,legs
    def measure(a,b,value):return dict(from_=a,to=b,label=label(value))
    def pair(k=1):
        k=float(k);offset=5
        return figure({'A':[0,0],'B':[3,0],'C':[0,4],'D':[offset,0],'E':[offset+3*k,0],'F':[offset,4*k]},
            [['A','B'],['B','C'],['C','A'],['D','E'],['E','F'],['F','D']])
    for level in (1,2,3):
        for i in range(24):
            angle=22+(3*i if i<12 else 2*i)+level
            if level==1:
                plan=['Сумма двух острых углов равна 90°.','Вычти известный острый угол из 90°.']
                text=f'В прямоугольном треугольнике ABC угол C прямой, угол A равен {angle}°. Найди угол B.';answer=90-angle;family='acute_separate'
            elif level==2:
                plan=['Сумма двух острых углов равна 90°.','Сложи числа отношения. Раздели 90° на число частей.','Умножь величину одной части на меньшее число отношения.']
                angle=25+i if i<12 else 10+i%12
                text=f'Острые углы прямоугольного треугольника ABC относятся как ${angle}:{90-angle}$. Найди меньший угол.';answer=min(angle,90-angle);family='acute_ratio'
            else:
                plan=['Сумма двух острых углов равна 90°.','Вычти разницу углов из 90°. Останутся два одинаковых меньших угла.','Раздели остаток пополам.']
                diff=10+2*i;angle=(90-diff)/2
                text=f'В прямоугольном треугольнике ABC угол B больше угла A на {diff}°. Найди угол A.';answer=sp.Rational(90-diff,2);family='acute_difference'
            add('angles','10.2.1.acute',level,i,text,answer,
                plan,'extra_'+family,
                right_figure(8,8*math.tan(math.radians(angle))) | {'angles':[dict(vertex='A',label=f'{angle}°')] if level==1 else []},
                {'angle':angle,'difference':diff if level==3 else None,'answer_target':'other' if level==1 else 'min' if level==2 else 'first'})
            u,v,h=legs(i,level)
            if level==1:
                text=rf'В прямоугольном треугольнике ABC угол C прямой, $AC={fmt(u)}$, $AB={fmt(h)}$. Найди $\cos A$.';answer=u/h;target='ratio';measures=[measure('A','C',u),measure('A','B',h)]
            elif level==2:
                text=rf'В прямоугольном треугольнике ABC угол C прямой, $AB={fmt(h)}$, $\cos A={fmt(u/h)}$. Найди AC.';answer=u;target='adjacent';measures=[measure('A','B',h)]
            else:
                text=rf'В прямоугольном треугольнике ABC угол C прямой, $BC={fmt(v)}$, $\cos B={fmt(v/h)}$. Найди AB.';answer=h;target='hypotenuse';measures=[measure('B','C',v)]
            add('right','10.2.3.cos_ratio',level,i,text,answer,
                ['Определи данный угол, прилежащий к нему катет и гипотенузу.','Косинус — отношение прилежащего катета к гипотенузе.','Для прилежащего катета умножь гипотенузу на косинус; для гипотенузы раздели прилежащий катет на косинус.'],
                'extra_cosine',right_figure(u,v,measures,angle='B' if level==3 else 'A'),{'u':str(u),'v':str(v),'h':str(h),'target':target})
            short=sp.Rational(4+i+level,2 if level==3 else 1);hyp=2*short;long=short*sp.sqrt(3)
            if level==1:text=rf'В треугольнике ABC угол C прямой, угол A равен 30°, гипотенуза AB равна ${fmt(hyp)}$. Найди BC.';answer=short;target='short';given=[measure('A','B',hyp)]
            elif level==2:text=rf'В треугольнике ABC угол C прямой, угол A равен 30°, катет BC равен ${fmt(short)}$. Найди AB.';answer=hyp;target='hypotenuse';given=[measure('B','C',short)]
            else:text=rf'В треугольнике ABC угол C прямой, угол A равен 30°, катет BC равен ${fmt(short)}$. Найди AC.';answer=long;target='long';given=[measure('B','C',short)]
            g=right_figure(long,short,given);g['angles']=[dict(vertex='A',label='30°')]
            if i>=12:
                text=text.replace('угол A равен 30°','угол B равен 60°')
                g['angles']=[dict(vertex='B',label='60°')]
            add('right','10.2.3.leg30',level,i,text,answer,
                ['Если дан угол 60°, второй острый угол равен 30°. Найди катет напротив угла 30°. Это половина гипотенузы.','Если известен этот катет, удвой его для гипотенузы; если известна гипотенуза, раздели её пополам.','Другой катет при необходимости найди по теореме Пифагора: он равен короткому катету, умноженному на корень из трёх.'],
                'extra_leg30',g,{'short':str(short),'target':target})
            g=right_figure(u,v,[measure('A','B',h)] if level==1 else []);g['points']['M']=[float(u)/2,float(v)/2];g['segments'].append(['C','M']);g['equal_sides']=[['A','M'],['M','B']]
            if level==1:text=rf'В треугольнике ABC угол C прямой. CM — медиана к гипотенузе AB, $AB={fmt(h)}$. Найди CM.';answer=h/2;target='median'
            elif level==2:text=rf'В треугольнике ABC угол C прямой, CM — медиана к AB, $CM={fmt(h/2)}$. Найди AB.';answer=h;target='hypotenuse'
            else:text=rf'В треугольнике ABC угол C прямой, CM — медиана к гипотенузе AB, $AC={fmt(u)}$, $BC={fmt(v)}$. Найди CM.';answer=h/2;target='from_legs';g['measures']=[measure('A','C',u),measure('B','C',v)]
            add('right','10.2.3.hyp_median',level,i,text,answer,
                ['Убедись, что медиана проведена из вершины прямого угла к гипотенузе.','Такая медиана равна половине гипотенузы.','Если даны только катеты, сначала найди гипотенузу по Пифагору.'],
                'extra_hyp_median',g,{'u':str(u),'v':str(v),'h':str(h),'target':target})
            m=3+i+level;n=sp.Rational(m,2)
            left,right=(3,2) if i<12 else [(4,3),(5,2),(2,3),(5,4)][i%4]
            ac=left*m;bc=right*m;ad=left*n;db=right*n;ab=ad+db
            cx=sp.simplify((ac**2+ab**2-bc**2)/(2*ab));cy=sp.sqrt(ac**2-cx**2)
            g=figure({'A':[0,0],'B':[float(ab),0],'C':[float(cx),float(cy)],'D':[float(ad),0]},
                [['A','B'],['B','C'],['C','A'],['C','D']],measures=[measure('A','C',ac),measure('B','C',bc)])
            g['bisectors']=[dict(vertex='C',from_='A',via='D',to='B')]
            if level==1:text=rf'CD — биссектриса треугольника ABC, D лежит на AB. $AC={fmt(ac)}$, $BC={fmt(bc)}$, $DB={fmt(db)}$. Найди AD.';answer=ad;target='AD';g['measures'].append(measure('D','B',db))
            elif level==2:text=rf'CD — биссектриса треугольника ABC, D лежит на AB. $AC={fmt(ac)}$, $BC={fmt(bc)}$, $AD={fmt(ad)}$. Найди DB.';answer=db;target='DB';g['measures'].append(measure('A','D',ad))
            else:text=rf'CD — биссектриса треугольника ABC, D лежит на AB. $AC={fmt(ac)}$, $BC={fmt(bc)}$, $AB={fmt(ab)}$. Найди AD.';answer=ad;target='split'
            add('segments','10.2.6.bisector',level,i,text,answer,
                ['Биссектриса делит противоположную сторону в отношении прилежащих сторон: AD : DB = AC : BC.','Составь пропорцию, не меняя порядок соответствующих отрезков и сторон.','Если известна вся сторона AB, раздели её на сумму частей отношения и возьми нужную долю.'],
                'extra_bisector',g,{'ac':str(ac),'bc':str(bc),'ab':str(ab),'ad':str(ad),'db':str(db),'target':target})
            a=6+i+level;b=4+i%5;third=max(a,b);cx=(a*a+b*b-third*third)/(2*a);cy=math.sqrt(b*b-cx*cx)
            g=figure({'A':[0,0],'B':[a,0],'C':[cx,cy]},measures=[measure('A','B',a),measure('A','C',b)])
            if level==1:text=f'Две стороны треугольника равны {a} и {b}. Найди наименьшую возможную целую длину третьей стороны.';answer=abs(a-b)+1;target='min'
            elif level==2:text=f'Две стороны треугольника равны {a} и {b}. Найди наибольшую возможную целую длину третьей стороны.';answer=a+b-1;target='max'
            else:text=f'Две стороны треугольника равны {a} и {b}. Сколько целых значений может принимать длина третьей стороны?';answer=2*min(a,b)-1;target='count'
            add('similarity','10.2.2.triangle_inequality',level,i,text,answer,
                ['Третья сторона должна быть строго больше разности двух сторон по модулю и строго меньше их суммы.','Вычисли обе границы. Равенство не допускается: получится вырожденный треугольник.','Выбери наименьшее или наибольшее целое внутри границ, либо посчитай все целые значения по вопросу.'],
                'extra_triangle_inequality',g,{'a':a,'b':b,'target':target})
            g=pair()
            if level==1:text=rf'Треугольники ABC и DEF равны; вершины перечислены в соответствующем порядке. $AB={fmt(u)}$. Найди DE.';answer=u;target='side'
            elif level==2:text=rf'Треугольники ABC и DEF равны; вершины перечислены в соответствующем порядке. $BC={fmt(h)}$, $EF=2x+1$. Найди x.';answer=(h-1)/2;target='parameter'
            else:text=rf'Треугольники ABC и DEF равны; вершины перечислены в соответствующем порядке. Периметр ABC равен ${fmt(u+v+h)}$, $DE={fmt(u)}$, $EF={fmt(h)}$. Найди DF.';answer=v;target='perimeter'
            add('similarity','10.2.2.s2',level,i,text,answer,
                ['Из порядка вершин установи соответствие: A ↔ D, B ↔ E, C ↔ F.','В равных треугольниках соответствующие стороны равны.','При параметре составь равенство; при периметре вычти две известные стороны.'],
                'extra_congruence',g,{'u':str(u),'v':str(v),'h':str(h),'target':target})
            k=sp.Rational(2+i%3,2 if level==3 else 1);g=pair(k)
            if level==1:text=rf'Треугольники ABC и DEF подобны; вершины перечислены в соответствующем порядке. $AB={fmt(u)}$, $DE={fmt(k*u)}$, $BC={fmt(h)}$. Найди EF.';answer=k*h;target='side'
            elif level==2:text=rf'Треугольники ABC и DEF подобны; вершины перечислены в соответствующем порядке. $AB={fmt(u)}$, $DE={fmt(k*u)}$. Найди коэффициент подобия от ABC к DEF.';answer=k;target='factor'
            else:text=rf'Треугольники ABC и DEF подобны; вершины перечислены в соответствующем порядке. $AB={fmt(u)}$, $DE={fmt(k*u)}$. Периметр ABC равен ${fmt(u+v+h)}$. Найди периметр DEF.';answer=k*(u+v+h);target='perimeter'
            add('similarity','10.2.4.s2',level,i,text,answer,
                ['Установи соответствующие вершины и стороны по их порядку.','Для перехода от ABC к DEF найди коэффициент: DE : AB.','Каждая соответствующая длина и периметр умножаются на этот же коэффициент.'],
                'extra_similarity_sides',g,{'u':str(u),'v':str(v),'h':str(h),'k':str(k),'target':target})
            # Different factors give different mathematical probes, not renamed copies.
            k=[sp.Integer(2),sp.Integer(3),sp.Integer(4),sp.Rational(3,2),sp.Rational(5,2),sp.Rational(7,2),sp.Rational(4,3),sp.Rational(5,3),sp.Rational(7,3),sp.Rational(5,4),sp.Rational(7,4),sp.Rational(9,4)][i%12]+(4 if i>=12 else 0)
            g=pair(k)
            area=7+i+level
            if level==1:text=rf'Треугольники ABC и DEF подобны. Коэффициент подобия от ABC к DEF равен ${fmt(k)}$. Найди отношение площади DEF к площади ABC.';answer=k**2;target='ratio'
            elif level==2:text=rf'Треугольники ABC и DEF подобны, отношение площади DEF к площади ABC равно ${fmt(k**2)}$. Найди коэффициент подобия от ABC к DEF.';answer=k;target='factor'
            else:text=rf'Треугольники ABC и DEF подобны. Коэффициент подобия от ABC к DEF равен ${fmt(k)}$, площадь ABC равна {area}. Найди площадь DEF.';answer=area*k**2;target='area'
            if i>=12 and level!=2:
                text=rf'Треугольники ABC и DEF подобны, $AB=2$, $DE={fmt(2*k)}$. '+(
                    'Найди отношение площади DEF к площади ABC.' if level==1 else f'Площадь ABC равна {area}. Найди площадь DEF.')
            add('similarity','10.2.4.s4',level,i,text,answer,
                ['Уточни направление отношения: от ABC к DEF. Если даны стороны, коэффициент равен DE : AB.','Отношение площадей равно квадрату коэффициента подобия.','Для коэффициента извлеки положительный корень из отношения площадей; для новой площади умножь исходную на квадрат коэффициента.'],
                'extra_similarity_areas',g,{'k':str(k),'area':area,'target':target})
            base=5+i+level;height=3+i%5
            if level==3:base=base*sp.sqrt(2);height=height*sp.sqrt(2)
            area=sp.sympify(base)*height/2
            g=figure({'A':[0,0],'B':[float(base),0],'C':[float(base)/3,float(height)],'H':[float(base)/3,0]},
                [['A','B'],['B','C'],['C','A'],['C','H']],right=[dict(vertex='H',from_='A',to='C')])
            if level==2:text=rf'В треугольнике ABC $AB={fmt(base)}$, площадь равна ${fmt(area)}$. CH — высота к AB. Найди CH.';answer=height;target='height';g['measures']=[measure('A','B',base)]
            else:text=rf'В треугольнике ABC основание $AB={fmt(base)}$, высота $CH={fmt(height)}$. Найди площадь.';answer=area;target='area';g['measures']=[measure('A','B',base),measure('C','H',height)]
            add('area','10.2.5.s1',level,i,text,answer,
                ['Выбери основание и высоту, проведённую именно к этому основанию.','Площадь — половина произведения основания и высоты.','Если нужна высота, удвой площадь и раздели на основание.'],
                'extra_base_height_area',g,{'base':str(base),'height':str(height),'target':target})
            if level==1:text=rf'В треугольнике ABC угол C прямой, $AC={fmt(u)}$, $BC={fmt(v)}$. Найди площадь.';answer=u*v/2;target='area';given=[measure('A','C',u),measure('B','C',v)]
            elif level==2:text=rf'Площадь прямоугольного треугольника ABC с прямым углом C равна ${fmt(u*v/2)}$, $AC={fmt(u)}$. Найди BC.';answer=v;target='leg';given=[measure('A','C',u)]
            else:text=rf'В треугольнике ABC угол C прямой, $AB={fmt(h)}$, $AC={fmt(u)}$. Найди площадь.';answer=u*v/2;target='from_hypotenuse';given=[measure('A','B',h),measure('A','C',u)]
            add('area','10.2.5.s3',level,i,text,answer,
                ['В прямоугольном треугольнике катеты перпендикулярны: один является основанием, другой высотой.','Найди оба катета, при необходимости через теорему Пифагора.','Для площади умножь катеты и раздели на два; для неизвестного катета вырази его из этой формулы.'],
                'extra_right_area',right_figure(u,v,given),{'u':str(u),'v':str(v),'h':str(h),'target':target})
            side=2*(3+i+level)*(sp.sqrt(3) if level==3 else 1);area=side**2*sp.sqrt(3)/4
            if level==2:text=rf'Площадь равностороннего треугольника равна ${fmt(area)}$. Найди его сторону.';answer=side;target='side'
            else:text=rf'Сторона равностороннего треугольника равна ${fmt(side)}$. Найди его площадь.';answer=area;target='area'
            if i>=12:
                if level==2:
                    text=rf'Площадь равностороннего треугольника равна ${fmt(area)}$. Найди его периметр.';answer=3*side;target='perimeter'
                else:text=rf'Периметр равностороннего треугольника равен ${fmt(3*side)}$. Найди его площадь.'
            g=figure({'A':[0,0],'B':[8,0],'C':[4,4*math.sqrt(3)]},equal=[['A','B'],['B','C'],['C','A']])
            add('area','10.2.5.equilateral',level,i,text,answer,
                ['Высота равностороннего треугольника равна стороне, умноженной на корень из трёх и делённой на два.','Подставь высоту в формулу площади: получится квадрат стороны, умноженный на корень из трёх и делённый на четыре.','Периметр равностороннего треугольника в три раза больше стороны. В обратной задаче на площадь сначала найди квадрат стороны, затем извлеки положительный корень.'],
                'extra_equilateral_area',g,{'side':str(side),'target':target})
            ax=-2+i%4;ay=-3+i//4;bx=ax+4+level;by=(ay if level<3 else ay+2) if i<12 else ay+2+i%3;cx=ax+1;cy=ay+3+i%4
            if i>=12 and i%2==0:bx,by=ax,ay+4+level
            points={'A':[ax,ay],'B':[bx,by],'C':[cx,cy]};area=sp.Rational(abs((bx-ax)*(cy-ay)-(by-ay)*(cx-ax)),2)
            text=f'Вершины треугольника: A({ax}; {ay}), B({bx}; {by}), C({cx}; {cy}). Найди его площадь.'
            add('area','10.5.1.triangle_area',level,i,text,area,
                ['Если основание горизонтально или вертикально, найди его длину и перпендикулярную высоту по координатам.','В общем случае возьми половину модуля разности произведений разностей координат.','Модуль нужен, чтобы площадь не зависела от порядка обхода вершин.'],
                'extra_coordinate_area',cartesian(points,[['A','B'],['B','C'],['C','A']]),{'points':points})
