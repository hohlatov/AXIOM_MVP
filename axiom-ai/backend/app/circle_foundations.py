"""Extra introductory forms for the circle route."""
import math

import sympy as sp


def alternative(stage, i, base_variant, *, polar, angle, measure, diagram, fmt):
    """Build a new question and diagram; use the original metric figure where useful."""
    n=i+3
    _,_,base=base_variant(stage,1,3*i)
    g={**base,'angles':[],'measures':[]}
    p=g['points']
    if stage=='10.4.1.s1':
        r=n+3
        points={'A':[-r,0],'O':[0,0],'B':[r,0],'M':[-r+n,0]}
        return f'Диаметр AB проходит через центр O, OA = {r}. Точка M лежит на AB, AM = {n}. Найди MB.',2*r-n,diagram(points,[['A','B']],r,measures=[measure('A','O',r),measure('A','M',n)])
    if stage=='10.4.2.s1':
        a=24+3*i;b=30+i
        points={'O':[0,0],'A':polar(0),'B':polar(a),'C':polar(a+b)}
        return f'O — центр окружности. Луч OB проходит внутри угла AOC. Угол AOC равен {a+b}°, угол AOB — {a}°. Найди угол BOC.',b,diagram(points,[['O',k] for k in 'ABC'],angles=[angle('O','A','B',a)])
    if stage=='10.4.2.s2':
        a=44+4*i;points={'A':polar(-a/2),'B':polar(a/2),'C':polar(140),'D':polar(225)}
        return f'Точки C и D лежат на большей дуге AB окружности. Угол ACB равен {a//2}°. Найди угол ADB.',a//2,diagram(points,[['A','C'],['C','B'],['A','D'],['D','B']],angles=[angle('C','A','B',a//2),angle('D','A','B')])
    if stage=='10.4.2.s3':
        a,b,c=3*n,4*n,5*n
        points={'A':[-c/2,0],'B':[c/2,0],'C':[a*a/c-c/2,a*b/c]}
        return f'Треугольник ABC вписан в окружность, угол C равен 90°. AB = {c}, AC = {a}, BC = {b}. Найди длину диаметра окружности.',c,diagram(points,[['A','B'],['A','C'],['B','C']],c/2,right=[('C','A','B')],measures=[measure('A','B',c),measure('A','C',a),measure('B','C',b)])
    if stage=='10.4.1.s2':
        a=round(math.dist(p['A'],p['H']))
        g['measures']=[measure('A','H',a)]
        return f'Из центра O окружности опустили перпендикуляр OH на хорду AB. Известно, что AH = {a}. Найди HB.',a,g
    if stage=='10.4.3.s1':
        r=8;a=26+3*i;t=math.tan(math.radians(a))*r
        points={'O':[0,0],'A':[r,0],'P':[r,t]}
        return f'PA — касательная к окружности с центром O в точке A. Угол AOP равен {a}°. Найди угол APO.',90-a,diagram(points,[['O','A'],['A','P'],['P','O']],r,right=[('A','O','P')],angles=[angle('O','A','P',a)])
    if stage=='10.4.3.s2':
        r,t,d=15*n,20*n,25*n
        points={'P':[d,0],'A':[9*n,12*n],'B':[9*n,-12*n]}
        return f'PA и PB — касательные, проведённые из одной точки. PA = {t}, AB = {24*n}. Найди периметр треугольника PAB.',64*n,diagram(points,[['P','A'],['P','B'],['A','B']],r,measures=[measure('P','A',t),measure('A','B',24*n)])
    if stage=='10.4.2.s4':
        a=55+4*(i+3)
        # Extend BC beyond C; the exterior angle equals the opposite interior angle.
        points={**p,'M':[p['C'][j]+.75*(p['C'][j]-p['B'][j]) for j in range(2)]}
        return f'Четырёхугольник ABCD вписан в окружность. Сторону BC продолжили за C до точки M. Угол BAD равен {a}°. Найди угол DCM.',a,diagram(points,[*g['segments'],['C','M']],angles=[angle('A','B','D',a),angle('C','D','M')])
    if stage=='10.4.1.inscribed_circumscribed':
        r=n+2
        points={'A':[-r,-r],'B':[r,-r],'C':[r,r],'D':[-r,r],'O':[0,0],'M':[r,0]}
        return f'В квадрат ABCD вписана окружность радиуса {r}. Найди периметр квадрата.',8*r,diagram(points,[['A','B'],['B','C'],['C','D'],['D','A'],['O','M']],r,measures=[measure('O','M',r)])
    if stage=='10.4.3.s3':
        u,_,w=[(3,4,5),(5,12,13),(8,15,17),(20,21,29)][i%4]
        total=2*(n+1)*(1+sp.Rational(w,u))
        return f'В четырёхугольник ABCD вписана окружность. Сумма сторон AB и CD равна ${fmt(total)}$. Найди периметр четырёхугольника.',2*total,g
    if stage=='10.4.1.chord_products':
        a,b,c,d=(round(math.dist(p[k],p['H'])) for k in 'ABCD')
        return f'Хорды AB и CD пересекаются в точке H. AH = {a}, HB = {b}, HD = {d}. Найди CH.',c,{**g,'measures':[measure('A','H',a),measure('H','B',b),measure('H','D',d)]}
    if stage=='10.4.3.secant_product':
        tangent,whole,outer=[round(math.dist(p['P'],p[k])) for k in 'ACB']
        return f'Из точки P проведены касательная PA и секущая PBC. Точка B лежит между P и C. PA = {tangent}, PC = {whole}. Найди PB.',outer,{**g,'measures':[measure('P','A',tangent),measure('P','C',whole)]}
    raise ValueError(stage)
