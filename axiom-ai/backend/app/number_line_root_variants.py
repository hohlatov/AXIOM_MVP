"""Small varied roots, keeping older task IDs available for saved checks."""
from copy import deepcopy
from fractions import Fraction as F
import math


def add(cards):
    from .number_line_practice import axis,choices,REVISION
    old=[c for c in cards.values() if c.get('number_line_plan') and c['skill_id']=='1.6.1.s2' and 7 in c['oge_task_numbers']]
    for c in old:c['number_line_enabled']=False
    base=old[0];seen=set()
    def save(level,i,n,text,answer,steps,spec=None,**meta):
        signature=(level,text,str(spec))
        if signature in seen:return
        seen.add(signature)
        ident=f'kb:1.6.1:P7-roots-v2-{level}-{i}'
        c=deepcopy(base)
        for key in ('radicands','graph_spec','target_radicand'):c.pop(key,None)
        c.update(id=ident,bank_task_id=ident,difficulty=level,statement=text,answer=answer,solution='; '.join(steps),graph_spec=spec,
                 number_line_kind='number' if level==1 else 'point',answer_type='number' if level==1 else 'text',number_line_family='root_bounds' if level==1 else 'roots_on_axis' if level==2 else 'close_roots',
                 number_line_plan=steps,number_line_enabled=True,practice_revision=REVISION,target_radicand=n,**meta)
        cards[ident]=c
    values=[n for n in range(2,49) if math.isqrt(n)**2!=n]
    for i,n in enumerate(values):
        k=math.isqrt(n);start=max(0,k-1)
        options=[f'между ${j}$ и ${j+1}$' for j in range(start,start+4)]
        text,answer=choices(f'Между какими соседними целыми числами находится $\\sqrt{{{n}}}$?',options,f'между ${k}$ и ${k+1}$',i)
        save(1,i,n,text,answer,[f'Найди два соседних целых числа, квадраты которых окружают число ${n}$.','Сравни эти квадраты с числом под корнем. Сам корень будет между выбранными целыми числами.','Выбери нужный промежуток и запиши номер варианта.'])
    bands=[[2,3],[5,6,7,8],[10,11,12,13,14,15],[17,18,19,20,21,22,23,24]]
    close=[[5,6,7,8],[10,11,13,15],[17,19,21,24],[26,29,31,35]]
    for level in (2,3):
        for i in range(64):
            if level==2:
                group=i//4
                nums=[band[(group*(j+1)+group//3)%len(band)] for j,band in enumerate(bands)]
                lo,hi,st=1,5,F(1,2)
            else:
                group=(i//4)%4;nums=close[group];lo=group+2;hi=lo+1;st=F(1,10)
            rotation=(i//16)%4;names='ABCD'[rotation:]+'ABCD'[:rotation];target=i%4;n=nums[target]
            spec=axis(lo,hi,st,[(math.sqrt(v),name,True) for v,name in zip(nums,names)],{F(j) for j in range(lo,hi+1)})
            text=f'На прямой отмечены точки $A$, $B$, $C$, $D$. Какая соответствует числу $\\sqrt{{{n}}}$? В ответ запиши букву.'
            save(level,i,n,text,names[target],[f'Сравни число ${n}$ с квадратами соседних целых чисел. Так найдёшь промежуток для корня.','Найди этот промежуток на прямой. Если точек несколько, сравни число под корнем с квадратами соседних делений, чтобы уточнить положение.','Прочитай букву у нужной точки.'],spec,radicands=dict(zip(names,nums)))
