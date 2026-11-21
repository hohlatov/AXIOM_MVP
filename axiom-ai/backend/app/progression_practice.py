"""Graded, exact progression practice based on KB skills and OGE 14 families."""
from decimal import Decimal
from fractions import Fraction as F

REVISION='progression-path-v2'
ARITHMETIC=[('6.2.1.s1','Разность прогрессии'),('6.2.1.s2','Член по номеру'),('6.2.1.s3','Первый член'),('6.2.1.s4','Номер члена'),('6.2.1.two_terms','Два известных члена'),('6.2.2.s1','Сумма по крайним членам'),('6.2.2.s2','Сумма по первому члену и разности'),('6.2.2.s4','Задачи на прогрессию'),('6.2.2.adjusted','Сумма с изменениями')]
GEOMETRIC=[('6.3.1.s1','Знаменатель прогрессии'),('6.3.1.s2','Член по номеру'),('6.3.1.s3','Первый член'),('6.3.1.index','Номер члена'),('6.3.1.percent','Рост и уменьшение в процентах'),('6.3.2.s1','Сумма первых членов'),('6.3.2.s2','Сумма в задачах'),('6.3.1.threshold','Когда достигнута граница'),('6.3.2.s4','Задачи с изменением условий')]
STAGES=ARITHMETIC+GEOMETRIC
TITLES=dict(STAGES)
# Порядковые числительные для условий в духе ОГЭ: «в восьмом ряду», «во вторую неделю», «кроме третьего дня».
ORD_PREP={1:'первом',2:'втором',3:'третьем',4:'четвёртом',5:'пятом',6:'шестом',7:'седьмом',8:'восьмом',9:'девятом',10:'десятом',
          11:'одиннадцатом',12:'двенадцатом',13:'тринадцатом',14:'четырнадцатом',15:'пятнадцатом',16:'шестнадцатом',
          17:'семнадцатом',18:'восемнадцатом',19:'девятнадцатом',20:'двадцатом'}
ORD_ACC_F={2:'вторую',3:'третью',4:'четвёртую',5:'пятую'}
ORD_GEN_M={2:'второго',3:'третьего',4:'четвёртого',5:'пятого'}


def fmt(v):
    v=F(v)
    return str(v.numerator) if v.denominator==1 else rf'\dfrac{{{v.numerator}}}{{{v.denominator}}}'


def plural(n,one,few,many):
    n=abs(int(n))
    if n%10==1 and n%100!=11:return one
    if 2<=n%10<=4 and not 12<=n%100<=14:return few
    return many


def terminating(v):
    d=F(v).denominator
    while d%2==0:d//=2
    while d%5==0:d//=5
    return d==1


def dec(v):
    """Конечная десятичная дробь в школьной записи: 6,3; −50; иначе — обычная дробь."""
    v=F(v)
    if v.denominator==1:return str(v.numerator)
    if not terminating(v):return f'{v.numerator}/{v.denominator}'
    text=format(Decimal(v.numerator)/Decimal(v.denominator),'f')
    return text.rstrip('0').rstrip('.').replace('.',',')


def signed(v):
    """Число в тексте условия: типографский минус вместо дефиса."""
    return dec(v).replace('-','−')


def rounded(v,places=0):
    """School rounding for nonnegative quantities, with no float conversion."""
    scale=10**places;v=F(v)*scale
    return F((2*v.numerator+v.denominator)//(2*v.denominator),scale)


def add_variants(cards):
    for card in cards.values():
        card['oge_task_numbers']=[n for n in card['oge_task_numbers'] if n!=14]
    def add(sid,level,i,text,answer,plan,family,**spec):
        sub='.'.join(sid.split('.')[:3]);branch='arithmetic' if sid.startswith('6.2.') else 'geometric'
        ident=f'kb:{sub}:P14-{sid.rsplit(".",1)[-1]}-{level}-{i:02}'
        shown=dec(answer) if isinstance(answer,F) and terminating(answer) else str(answer)
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',
            topic='Арифметическая прогрессия' if branch=='arithmetic' else 'Геометрическая прогрессия',
            subtopic=TITLES[sid],subtopic_id=sub,skill_id=sid,skill=TITLES[sid],difficulty=level,
            statement=text,answer=shown,solution='; '.join(plan)+f' Ответ: {shown}.',
            requires_solution=False,requires_graph=False,graph_spec=None,workspace_type='short',answer_type='number',
            oge_task_numbers=[14],practice_revision=REVISION,progression_practice=True,
            progression_branch=branch,progression_plan=plan,progression_family=family,progression_spec=spec)
    for level in (1,2,3):
        for i in range(12):
            a=F(2+i);d=F(1+i%4);n=4+i%7
            if level==2:d=-d if i%2 else d;a+=10
            if level==3:a=F(3*i-8,2);d=F((-1 if i%2 else 1)*(i%4+1),2);n+=8
            end=a+(n-1)*d
            seq=',\\ '.join(fmt(a+j*d) for j in range(3))
            add('6.2.1.s1',level,i,rf'Арифметическая прогрессия начинается так: ${seq},\ldots$. Найди её разность $d$.',d,
                [r'Разность показывает, сколько прибавляют при одном переходе: $d=a_2-a_1$.',rf'Вычти первый член из второго: $({fmt(a+d)})-({fmt(a)})$. Проверь такой же переход от второго к третьему.'],'difference',a=a,d=d,n=n)
            add('6.2.1.s2',level,i,rf'В арифметической прогрессии $a_1={fmt(a)}$, $d={fmt(d)}$. Найди $a_{{{n}}}$.',end,
                [r'От первого до n-го члена — $n-1$ переходов. Используй $a_n=a_1+(n-1)d$.',rf'Подставь данные: ${fmt(a)}+({n}-1)\cdot({fmt(d)})$. Сначала посчитай переходы, затем умножь на разность и прибавь первый член.'],'nth',a=a,d=d,n=n)
            add('6.2.1.s3',level,i,rf'В арифметической прогрессии $a_{{{n}}}={fmt(end)}$, $d={fmt(d)}$. Найди $a_1$.',a,
                [r'Из формулы $a_n=a_1+(n-1)d$ вырази $a_1=a_n-(n-1)d$.',rf'Вычисли ${fmt(end)}-({n}-1)\cdot({fmt(d)})$. При отрицательной разности следи за знаком вычитания.'],'first',a=a,d=d,n=n)
            add('6.2.1.s4',level,i,rf'В арифметической прогрессии $a_1={fmt(a)}$, $d={fmt(d)}$. Какой номер имеет член, равный ${fmt(end)}$?',n,
                [r'Запиши $a_n=a_1+(n-1)d$ и вырази $n=1+(a_n-a_1):d$.',rf'Вычисли $1+(({fmt(end)})-({fmt(a)})):({fmt(d)})$. Номер должен быть натуральным. Проверь найденный номер в исходной формуле.'],'index',a=a,d=d,n=n)
            k=2+i%3;m=k+2+i%4;target=m+2+level
            ak=a+(k-1)*d;am=a+(m-1)*d
            add('6.2.1.two_terms',level,i,rf'В арифметической прогрессии $a_{{{k}}}={fmt(ak)}$, $a_{{{m}}}={fmt(am)}$. Найди $a_{{{target}}}$.',a+(target-1)*d,
                [rf'Между известными членами ${m}-{k}$ переходов. Найди $d=(({fmt(am)})-({fmt(ak)})):({m}-{k})$.',rf'От члена с номером ${m}$ до искомого — ${target}-{m}$ переходов. Используй $a_{{{target}}}=a_{{{m}}}+({target}-{m})d$.'],'two_terms',a=a,d=d,k=k,m=m,n=target)
            total=n*(a+end)/2
            add('6.2.2.s1',level,i,rf'В арифметической прогрессии $a_1={fmt(a)}$, $a_{{{n}}}={fmt(end)}$. Найди сумму первых ${n}$ членов.',total,
                [r'Сумма равна полусумме крайних членов, умноженной на их количество: $S_n=\dfrac{a_1+a_n}{2}\cdot n$.',rf'Подставь: $\dfrac{{({fmt(a)})+({fmt(end)})}}{{2}}\cdot {n}$. Сложи крайние члены, раздели на два и умножь на число членов.'],'sum_ends',a=a,d=d,n=n)
            add('6.2.2.s2',level,i,rf'В арифметической прогрессии $a_1={fmt(a)}$, $d={fmt(d)}$. Найди $S_{{{n}}}$.',total,
                [r'Если последний член неизвестен, используй $S_n=\dfrac{2a_1+(n-1)d}{2}\cdot n$.',rf'Запиши $\dfrac{{2\cdot({fmt(a)})+({n}-1)\cdot({fmt(d)})}}{{2}}\cdot {n}$. Соблюдай порядок действий.'],'sum_step',a=a,d=d,n=n)
            # Сюжеты ОГЭ 14: ряды зала, охлаждение, амфитеатр по двум рядам, торможение, путь поезда, все места амфитеатра.
            # Охлаждение и время отсчитываются от начального момента — без «n−1»; ряды и секунды — от первого члена.
            if level==1 and i%2==0:
                start=18+i;step=2+i%3;row=5+i%9;value=F(start+(row-1)*step)
                text=f'В первом ряду кинозала {start} {plural(start,"место","места","мест")}, а в каждом следующем ряду на {step} {plural(step,"место","места","мест")} больше, чем в предыдущем. Сколько мест в {ORD_PREP[row]} ряду?'
                plan=[f'Первый ряд уже дан. До {row}-го ряда — {row}−1 переходов.',rf'Вычисли ${start}+({row}-1)\cdot {step}$.'];family='seats';spec=dict(kind='seats',a=start,d=step,n=row)
            elif level==1:
                start=F(-(i%5)*2 if i%3 else 10+i);step=3+i%5;time=4+i%5;value=start-time*step
                text=(f'При проведении опыта вещество равномерно охлаждали. Каждую минуту его температура уменьшалась на {step} °C. '
                      f'Начальная температура вещества составляла {signed(start)} °C. Найдите температуру вещества через {time} {plural(time,"минуту","минуты","минут")} после начала опыта. Ответ дайте в градусах Цельсия.')
                plan=[f'От начала опыта до момента через {time} мин. проходит ровно {time} изменений — один вычитать не нужно.',rf'Вычисли $({fmt(start)})-{time}\cdot {step}$. При охлаждении температура уменьшается.'];family='cooling';spec=dict(kind='cooling',a=start,d=-step,n=time)
            elif level==2 and i%2==0:
                first=10+i;step=2+i%3;rows=16+i;k=3+i%4;m=k+4+i%3
                ak=first+(k-1)*step;am=first+(m-1)*step;value=F(first+(rows-1)*step)
                text=(f'В амфитеатре {rows} {plural(rows,"ряд","ряда","рядов")}, причём в каждом следующем ряду на одно и то же число мест больше, чем в предыдущем. '
                      f'В {ORD_PREP[k]} ряду {ak} {plural(ak,"место","места","мест")}, а в {ORD_PREP[m]} ряду {am} {plural(am,"место","места","мест")}. Сколько мест в последнем ряду амфитеатра?')
                plan=[rf'Между {k}-м и {m}-м рядами {m}−{k} переходов: $d=({am}-{ak}):({m}-{k})$.',f'Последний ряд — {rows}-й. От {m}-го ряда до него {rows}−{m} переходов.',rf'Вычисли ${am}+({rows}-{m})\cdot d$.']
                family='two_rows';spec=dict(kind='two_rows',a=first,d=step,n=rows,k=k,m=m)
            elif level==2:
                step=2+i%3;time=4+i%4;start=step*(time+1)+i%5;value=F(time*(2*start-(time-1)*step),2)
                text=(f'Водитель автомобиля начал торможение. За первую секунду после начала торможения автомобиль проехал {start} м, а за каждую следующую секунду он проезжал на {step} м меньше, чем за предыдущую. '
                      f'Сколько метров автомобиль прошёл за первые {time} {plural(time,"секунду","секунды","секунд")} торможения?')
                plan=[f'Нужен весь путь: сумма расстояний за {time} секунд. Разность прогрессии отрицательная: −{step}.',rf'Используй $S=\dfrac{{2\cdot {start}-({time}-1)\cdot {step}}}{{2}}\cdot {time}$.'];family='braking';spec=dict(kind='sum',a=start,d=-step,n=time)
            elif i%2==0:
                first=F(3+i%5,10);step=F(1+i%2,10);time=6+i%5;value=time*(2*first+(time-1)*step)/2
                text=(f'Поезд начал движение от станции. За первую секунду он прошёл {dec(first)} м, а за каждую следующую секунду — на {dec(step)} м больше, чем за предыдущую. '
                      f'Сколько метров поезд прошёл за первые {time} {plural(time,"секунду","секунды","секунд")} движения?')
                plan=[f'Путь за каждую секунду — арифметическая прогрессия: $a_1={dec(first)}$, $d={dec(step)}$.',rf'Весь путь за {time} секунд — сумма: $S=\dfrac{{2a_1+({time}-1)d}}{{2}}\cdot {time}$.','Считай с десятичными дробями аккуратно; ответ — конечная десятичная дробь.']
                family='train';spec=dict(kind='sum',a=first,d=step,n=time)
            else:
                rows=10+i;first=15+i;step=2+i%3;value=F(rows*(2*first+(rows-1)*step),2)
                text=(f'В амфитеатре {rows} {plural(rows,"ряд","ряда","рядов")}. В первом ряду {first} {plural(first,"место","места","мест")}, а в каждом следующем ряду на {step} {plural(step,"место","места","мест")} больше, чем в предыдущем. '
                      'Сколько всего мест в амфитеатре?')
                plan=[f'Число мест по рядам — арифметическая прогрессия: $a_1={first}$, $d={step}$, рядов {rows}.',rf'Всего мест — сумма: $S=\dfrac{{2\cdot {first}+({rows}-1)\cdot {step}}}{{2}}\cdot {rows}$.'];family='seats_total';spec=dict(kind='sum',a=first,d=step,n=rows)
            add('6.2.2.s4',level,i,text,value,plan,family,**spec)
            weeks=6+i%4;first=10+2*i;inc=2+2*(i%3);skip=2+i%3
            planned=F(weeks*(2*first+(weeks-1)*inc),2);removed=first+(skip-1)*inc
            if level==1:
                text=(f'В первый день изготовили {first} деталей, а каждый следующий день планировали выпускать на {inc} {plural(inc,"деталь","детали","деталей")} больше, чем в предыдущий. '
                      f'За {weeks} дней план выполнили полностью, кроме {ORD_GEN_M[skip]} дня: в этот день производство остановили. Остальные дни прошли по плану. Сколько деталей изготовили за эти {weeks} дней?')
                value=planned-removed;detail=f'Вычти из общей суммы весь план {skip}-го дня.'
            elif level==2:
                text=(f'В первую неделю бегун планировал пробежать {first} км, а каждую следующую неделю — на {inc} км больше, чем в предыдущую. Он тренировался {weeks} недель, но '
                      f'{"во" if skip==2 else "в"} {ORD_ACC_F[skip]} неделю пробежал только половину плана. Остальные недели прошли по плану. Сколько километров он пробежал всего?')
                value=planned-F(removed,2);detail=f'Вычти половину плана {skip}-й недели: другая половина выполнена.'
            else:
                extra=2+i%4
                text=(f'В первый день изготовили {first} деталей, а каждый следующий день план увеличивали на {inc} {plural(inc,"деталь","детали","деталей")}. За {weeks} дней план выполнили, '
                      f'кроме {ORD_GEN_M[skip]} дня: в этот день изготовили на {extra} {plural(extra,"деталь","детали","деталей")} меньше плана. В последний день изготовили на {2*extra} деталей больше плана. Сколько деталей изготовили всего?')
                value=planned+extra;detail=f'Из суммы плана вычти недостачу {extra} и прибавь дополнительные {2*extra} деталей.'
            add('6.2.2.adjusted',level,i,text,value,[rf'Сначала найди сумму по исходному плану: $S=\dfrac{{2\cdot {first}+({weeks}-1)\cdot {inc}}}{{2}}\cdot {weeks}$.',rf'План {skip}-го дня или недели: ${first}+({skip}-1)\cdot {inc}$.',detail],'adjusted',a=first,d=inc,n=weeks,skip=skip)
            # Geometric cases: integers, alternating signs, fractional ratios.
            b=F(2+i);q=F(2+i%2);gn=3+i%4
            if level==2:q=F(-2 if i%2 else 3);gn+=1
            if level==3:q=F(1,2) if i%2 else F(3,2);b*=2**(gn-1)
            bn=b*q**(gn-1);gseq=',\\ '.join(fmt(b*q**j) for j in range(3))
            add('6.3.1.s1',level,i,rf'Геометрическая прогрессия начинается так: ${gseq},\ldots$. Найди её знаменатель $q$.',q,
                [r'Знаменатель — множитель одного перехода: $q=b_2:b_1$. Его находят делением, а не вычитанием.',rf'Раздели $({fmt(b*q)}):({fmt(b)})$. Проверь, что следующий член получается умножением на тот же множитель.'],'ratio',b=b,q=q,n=gn)
            add('6.3.1.s2',level,i,rf'В геометрической прогрессии $b_1={fmt(b)}$, $q={fmt(q)}$. Найди $b_{{{gn}}}$.',bn,
                [r'От первого до n-го члена — $n-1$ умножений: $b_n=b_1q^{n-1}$.',rf'Вычисли $({fmt(b)})\cdot({fmt(q)})^{{{gn}-1}}$. Сначала степень, затем произведение. При отрицательном знаменателе учитывай чётность степени.'],'nth',b=b,q=q,n=gn)
            if level>=2:
                # Сюжеты ОГЭ: распад изотопа (вдвое за T минут) и рост колонии (в k раз за T минут).
                periods=gn-1;T=[8,9,10,12,15,20][i%6]
                if i%2:
                    cq=F(1,2);initial=F(5+i)*2**periods
                    text=(f'В ходе распада радиоактивного изотопа его масса уменьшается вдвое каждые {T} минут. В начальный момент масса изотопа составляла {fmt(initial)} мг. '
                          f'Найдите массу изотопа через {T*periods} минут. Ответ дайте в миллиграммах.')
                else:
                    cq=F(2+(i//2)%2);initial=F(2+i)
                    text=(f'В ходе биологического эксперимента в чашку Петри с питательной средой поместили колонию микроорганизмов массой {fmt(initial)} мг. '
                          f'За каждые {T} минут масса колонии увеличивается в {fmt(cq)} раза. Найдите массу колонии через {T*periods} минут после начала эксперимента. Ответ дайте в миллиграммах.')
                mass=initial*cq**periods
                add('6.3.1.s2',level,i+20,text,mass,
                    [f'Найди число полных периодов: ${T*periods}:{T}$. Начальная масса дана до первого изменения.',r'При уменьшении вдвое множитель $q=\dfrac12$, при увеличении в k раз $q=k$.',rf'Умножь начальную массу на множитель в степени, равной числу периодов: ${fmt(initial)}\cdot({fmt(cq)})^{{{periods}}}$.'],'decay' if cq<1 else 'growth',b=initial,q=cq,n=periods+1)
            add('6.3.1.s3',level,i,rf'В геометрической прогрессии $b_{{{gn}}}={fmt(bn)}$, $q={fmt(q)}$. Найди $b_1$.',b,
                [r'Из $b_n=b_1q^{n-1}$ получаем $b_1=b_n:q^{n-1}$.',rf'Вычисли $({fmt(bn)}):({fmt(q)})^{{{gn}-1}}$. Проверь ответ последовательным умножением.'],'first',b=b,q=q,n=gn)
            # Positive q != 1 guarantees a unique index.
            iq=F(2 if level<3 else 1,1 if level<3 else 2);ib=F(3+i)* (2**(gn-1) if level==3 else 1);target=ib*iq**(gn-1)
            add('6.3.1.index',level,i,rf'В геометрической прогрессии $b_1={fmt(ib)}$, $q={fmt(iq)}$. Какой номер имеет член ${fmt(target)}$?',gn,
                [rf'Начни с ${fmt(ib)}$ и каждый раз умножай на ${fmt(iq)}$, пока не получишь заданное число.',r'Первому члену соответствует номер 1. Если сделано k переходов, номер равен $k+1$. Проверь по $b_n=b_1q^{n-1}$.'],'index',b=ib,q=iq,n=gn)
            rate=[5,8,10,12,15,20,25,30,35,40,45,50][i];periods=2+i%4;initial=1000+100*i;growth=i%2==0;pq=1+F(rate,100) if growth else 1-F(rate,100)
            if level==1:
                text=f'Величина каждый месяц '+('увеличивается' if growth else 'уменьшается')+f' на {rate}% от текущего значения. На какое число нужно умножать её каждый месяц?'
                value=pq;plan=[r'Процент переведи в долю: $p:100$.',r'При росте множитель $q=1+p:100$, при уменьшении $q=1-p:100$. Подставь данный процент и вычисли множитель.'];places=None
            else:
                places=0 if level==2 else 2;rule='до целых' if places==0 else 'до сотых'
                years=f'{periods} {plural(periods,"год","года","лет")}'
                if growth and i%4==0:
                    unit='подписчиков';days=f'{periods} {plural(periods,"день","дня","дней")}'
                    text=(f'В первый день у блогера было {initial} подписчиков. Каждый следующий день количество подписчиков увеличивается на {rate}% по сравнению с предыдущим днём. '
                          f'Сколько подписчиков станет у блогера через {days}? Ответ округлите {rule}.')
                    places=0;text=text.replace(' до сотых.',' до целых.')
                elif not growth and i%4==1:
                    text=(f'Автомобиль стоит {initial} тыс. рублей. Каждый год его цена уменьшается на {rate}% от цены предыдущего года. '
                          f'Сколько тысяч рублей будет стоить автомобиль через {years}? Ответ округлите {rule}.')
                else:
                    text=(f'Первоначальная стоимость оборудования — {initial} рублей. Каждый год она '+('увеличивается' if growth else 'уменьшается')+f' на {rate}% от текущей стоимости. '
                          f'Какой она станет через {years}? Ответ дайте в рублях, округлите {rule}.')
                value=rounded(initial*pq**periods,places);plan=[rf'Найди множитель одного периода: $q=1'+('+' if growth else '-')+rf'\dfrac{{{rate}}}{{100}}$.',rf'От начального момента прошло {periods} полных периодов. Вычисли ${initial}\cdot q^{{{periods}}}$. Степень равна числу периодов, а не на один меньше.','Округляй только конечный результат до указанного разряда.']
            add('6.3.1.percent',level,i,text,value,plan,'percent',initial=initial,q=pq,n=periods,places=places)
            # Сумма геометрической прогрессии: знаменатель всегда отличен от 1 — иначе прогрессия вырождается в константу.
            total=sum((b*q**j for j in range(gn)),F(0))
            add('6.3.2.s1',level,i,rf'В геометрической прогрессии $b_1={fmt(b)}$, $q={fmt(q)}$. Найди сумму первых ${gn}$ членов.',total,
                [r'Для $q\ne1$ сумма первых n членов равна $S_n=b_1\dfrac{q^n-1}{q-1}$. В сумме степень n, а не n−1.',rf'Подставь $({fmt(b)})\cdot\dfrac{{({fmt(q)})^{{{gn}}}-1}}{{({fmt(q)})-1}}$. Вычисли степень, разности и дробь по порядку.'],'sum',b=b,q=q,n=gn)
            first=2+i;gq=2+i%2;days=3+i%4+level-1
            if level<3:
                text=(f'В первый день отправили {first} {plural(first,"сообщение","сообщения","сообщений")}, а в каждый следующий день — в {gq} раза больше, чем в предыдущий. '
                      f'Сколько сообщений отправили за {days} {plural(days,"день","дня","дней")}?')
            else:
                first=3+i%4;days=5+i%3
                text=(f'В первый день эпидемии заболело {first} {plural(first,"человек","человека","человек")}. Каждый следующий день количество новых заболевших увеличивается в {gq} раза по сравнению с предыдущим днём. '
                      f'Сколько всего человек заболеет за первые {days} {plural(days,"день","дня","дней")}?')
            value=sum((first*gq**j for j in range(days)),F(0))
            add('6.3.2.s2',level,i,text,value,[f'Нужно общее количество за {days} дней: сумма, а не количество только за последний день.',rf'Первый член ${first}$, знаменатель ${gq}$. Используй $S={first}\cdot\dfrac{{{gq}^{{{days}}}-1}}{{{gq}-1}}$.'],'sum_context',b=first,q=gq,n=days)
            if level==1:
                height=F((i+2)*2**(4+i%3));hq=F(1,2);limit=height/2**(2+i%3);j=1
                while height*hq**(j-1)>=limit:j+=1
                text=rf'Первый член геометрической прогрессии равен ${fmt(height)}$, знаменатель $q=\dfrac12$. Какой член впервые станет строго меньше ${fmt(limit)}$? Запиши его номер.'
                plan=[r'Первому члену соответствует номер 1. Деление пополам увеличивает номер на один.',r'Сравнивай каждый член с границей. При строгом «меньше» равенство ещё не подходит. Остановись на первом подходящем члене.']
                add('6.3.1.threshold',level,i,text,j,plan,'threshold',b=height,q=hq,limit=limit)
            else:
                # ОГЭ: мячик «в первый раз не достигнет высоты» — высота строго меньше границы; граница не совпадает ни с одной высотой.
                k=2 if level==2 else 3;hq=F(1,k);height=F(10*(i+3)*k**2);j=3+i%3
                lower,upper=height*hq**(j-1),height*hq**(j-2)
                limit=(lower+upper)//2
                assert lower<limit<upper
                text=(f'Каучуковый мячик с силой бросили на асфальт. Отскочив, мячик подпрыгнул на {dec(height/100)} м, а при каждом следующем прыжке он поднимался на высоту '
                      +('вдвое меньше предыдущей' if k==2 else 'в три раза меньше предыдущей')+f'. При каком по счёту прыжке мячик в первый раз не достигнет высоты {limit} см?')
                plan=['Переведи высоту первого прыжка в сантиметры: умножь на 100.',f'Высоты прыжков — геометрическая прогрессия со знаменателем $\\dfrac1{{{k}}}$. Первому прыжку соответствует номер 1.',f'Ищи первый прыжок, высота которого меньше {limit} см: «не достигнет высоты» означает строго меньше.']
                add('6.3.1.threshold',level,i,text,j,plan,'threshold',b=height,q=hq,limit=F(limit))
            if level==3:
                initial=2+i;factor=2+i%2;boundary=100+25*i;count=1;acc=F(initial)
                while acc<=boundary:
                    count+=1;acc+=initial*factor**(count-1)
                text=(f'В первый день отправили {initial} {plural(initial,"сообщение","сообщения","сообщений")}, а в каждый следующий день — в {factor} раза больше, чем в предыдущий. '
                      f'За сколько дней общее количество отправленных сообщений впервые превысит {boundary}?')
                add('6.3.1.threshold',level,i+20,text,count,
                    [f'Нужно сравнивать с {boundary} сумму сообщений за все дни, а не число за последний день.',f'Начни с первого дня. Для каждого следующего дня умножай число сообщений предыдущего дня на {factor} и прибавляй к накопленной сумме.',f'Считай дни до первого строгого превышения {boundary}. Проверь, что сумма за предыдущее число дней ещё не превышает границу.'],'cumulative_threshold',b=initial,q=factor,limit=boundary)
            initial=4+i;factor=2+i%2;t1=2+i%3;t2=1+level
            value=F(initial)*factor**t1/2*factor**t2
            if level<3:
                text=(f'Масса колонии в начале опыта — {initial} мг. Каждые 10 минут масса увеличивается в {factor} раза. Через {10*t1} минут половину колонии удалили, а оставшаяся колония продолжила расти с тем же множителем. '
                      f'Какой стала масса колонии через {10*(t1+t2)} минут после начала опыта? Ответ дайте в миллиграммах.')
                plan=[f'До удаления прошло ${10*t1}:10$ периодов. Умножь начальную массу на множитель в этой степени.',f'Удали половину: раздели полученную массу на 2. Затем посчитай оставшиеся периоды: $({10*(t1+t2)}-{10*t1}):10$.',f'Умножь оставшуюся массу на ${factor}$ в степени, равной числу оставшихся периодов.'];family='intervention'
                spec=dict(initial=initial,factor=factor,t1=t1,t2=t2)
            else:
                initial=1000+100*i;deposit=100+10*i;rates=[F(11,10),F(9,10),F(6,5)];value=F(initial)
                for r in rates:value=value*r+deposit
                value=rounded(value,2)
                text=(f'На вклад положили {initial} рублей. В конце первого месяца сумма увеличилась на 10%, второго — уменьшилась на 10%, третьего — увеличилась на 20%. После каждого изменения на счёт добавляли {deposit} рублей. '
                      'Какая сумма стала на счёте после третьего пополнения? Ответ округлите до сотых рубля.')
                plan=[r'Проценты каждый раз относятся к текущей сумме. Множители месяцев: $1+10:100$, $1-10:100$, $1+20:100$.',f'В каждом месяце сначала умножай текущую сумму на множитель, затем прибавляй {deposit} руб. Повтори по порядку для трёх месяцев.',r'Из-за пополнений и разных процентов вся последовательность не является геометрической прогрессией. Считай по этапам; округли только конечную сумму.'];family='changing_rates'
                spec=dict(initial=initial,deposit=deposit,rates=[str(r) for r in rates])
            add('6.3.2.s4',level,i,text,value,plan,family,**spec)


def rank(card,previous,pool):
    return (sum(c.get('progression_family')==card['progression_family'] for c in previous[-4:]),
            sum(c['answer']==card['answer'] for c in previous[-6:]))
