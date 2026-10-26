"""Graded, exact progression practice based on KB skills and OGE 14 families."""
from fractions import Fraction as F

REVISION='progression-path-v1'
ARITHMETIC=[('6.2.1.s1','Разность прогрессии'),('6.2.1.s2','Член по номеру'),('6.2.1.s3','Первый член'),('6.2.1.s4','Номер члена'),('6.2.1.two_terms','Два известных члена'),('6.2.2.s1','Сумма по крайним членам'),('6.2.2.s2','Сумма по первому члену и разности'),('6.2.2.s4','Задачи на прогрессию'),('6.2.2.adjusted','Сумма с изменениями')]
GEOMETRIC=[('6.3.1.s1','Знаменатель прогрессии'),('6.3.1.s2','Член по номеру'),('6.3.1.s3','Первый член'),('6.3.1.index','Номер члена'),('6.3.1.percent','Рост и уменьшение в процентах'),('6.3.2.s1','Сумма первых членов'),('6.3.2.s2','Сумма в задачах'),('6.3.1.threshold','Когда достигнута граница'),('6.3.2.s4','Задачи с изменением условий')]
STAGES=ARITHMETIC+GEOMETRIC
TITLES=dict(STAGES)


def fmt(v):
    v=F(v)
    return str(v.numerator) if v.denominator==1 else rf'\dfrac{{{v.numerator}}}{{{v.denominator}}}'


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
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',
            topic='Арифметическая прогрессия' if branch=='arithmetic' else 'Геометрическая прогрессия',
            subtopic=TITLES[sid],subtopic_id=sub,skill_id=sid,skill=TITLES[sid],difficulty=level,
            statement=text,answer=str(answer),solution='; '.join(plan)+f' Ответ: {answer}.',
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
            # Applied families deliberately distinguish t=0 from the first term.
            start=20+i;step=2+i%4;time=3+i%6
            if level==1:
                text=f'В первом ряду зала {start} мест. В каждом следующем ряду больше мест. Прибавка в каждом ряду — {step}. Сколько мест в ряду с номером {time}?'
                value=start+(time-1)*step;plan=[f'Первый ряд уже дан. До ряда с номером {time} сделай ${time}-1$ переходов.',rf'Вычисли ${start}+({time}-1)\cdot {step}$.'];family='seats'
            elif level==2:
                start=-i;step=2+i%5
                text=f'В начальный момент температура вещества была {start} °C. Каждую минуту она уменьшалась на {step} °C. Какой станет температура через {time} мин? Ответ дай в градусах Цельсия.'
                value=start-time*step;plan=[f'От начального момента до конца {time} минут проходит ровно {time} изменений. Здесь не нужно вычитать один из времени.',rf'Вычисли $({start})-{time}\cdot {step}$. При охлаждении температура уменьшается.'];family='cooling'
            else:
                step=2+i%3;start=step*(time+2)+i
                text=f'При торможении автомобиль за первую секунду проехал {start} м, а за каждую следующую — на {step} м меньше. Какой путь он прошёл за время торможения, если оно длилось {time} с? Ответ дай в метрах.'
                value=F(time*(2*start-(time-1)*step),2);plan=[f'Нужен общий путь: сумма расстояний за {time} секунд. Разность отрицательная.',rf'Используй $S=\dfrac{{2\cdot {start}-({time}-1)\cdot {step}}}{{2}}\cdot {time}$. Последний отрезок пути должен оставаться неотрицательным.'];family='braking'
            add('6.2.2.s4',level,i,text,value,plan,family,start=start,step=step,n=time)
            weeks=6+i%4;first=10+2*i;inc=2+2*(i%3);skip=2+i%3
            planned=F(weeks*(2*first+(weeks-1)*inc),2);removed=first+(skip-1)*inc
            if level==1:
                text=f'В первый день изготовили {first} деталей, каждый следующий день планировали увеличивать выпуск на {inc} шт. За {weeks} дней план выполнен, кроме дня с номером {skip}: в этот день производство остановили. Сколько деталей изготовили? План остальных дней не меняли.'
                value=planned-removed;detail='Вычти из общей суммы весь план пропущенного дня.'
            elif level==2:
                text=f'В первую неделю бегун планировал {first} км, каждую следующую — на {inc} км больше. Он тренировался {weeks} недель, но в неделю с номером {skip} пробежал половину плана. Остальные недели прошли по плану. Сколько километров он пробежал всего?'
                value=planned-removed/2;detail='Вычти половину плана изменённой недели: другая половина выполнена.'
            else:
                extra=2+i%4
                text=f'В первый день изготовили {first} деталей, каждый следующий день план увеличивали на {inc} шт. За {weeks} дней план выполнили, кроме дня с номером {skip}: в этот день изготовили на {extra} деталей меньше плана. В последний день изготовили на {2*extra} деталей больше плана. Сколько деталей изготовили всего?'
                value=planned+extra;detail=f'Из суммы плана вычти недостачу {extra} и прибавь дополнительные {2*extra} деталей.'
            add('6.2.2.adjusted',level,i,text,value,[rf'Сначала найди сумму по исходному плану: $S=\dfrac{{2\cdot {first}+({weeks}-1)\cdot {inc}}}{{2}}\cdot {weeks}$.',rf'План дня или недели с номером {skip}: ${first}+({skip}-1)\cdot {inc}$.',detail],'adjusted',a=first,d=inc,n=weeks,skip=skip)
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
                periods=gn-1;initial=F(3+i)*2**periods;cq=F(1,2) if i%2 else F(2)
                mass=initial*cq**periods
                text=f'В начальный момент масса вещества — {fmt(initial)} мг. За каждые 10 минут она '+('уменьшается вдвое' if cq<1 else 'увеличивается вдвое')+f'. Найди массу через {10*periods} минут. Ответ дай в миллиграммах.'
                add('6.3.1.s2',level,i+20,text,mass,
                    [f'Найди число полных периодов: ${10*periods}:10$. Начальное значение дано до первого изменения.',r'При удвоении множитель $q=2$, при уменьшении вдвое $q=\dfrac12$.',rf'Умножь исходную массу на множитель в степени, равной числу периодов: $({fmt(initial)})\cdot({fmt(cq)})^{{{10*periods}:10}}$.'],'decay' if cq<1 else 'growth',b=initial,q=cq,n=periods+1)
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
                places=0 if level==2 else 2
                text=f'Первоначальная стоимость оборудования — {initial} руб. Каждый год она '+('увеличивается' if growth else 'уменьшается')+f' на {rate}% от текущей стоимости. Какой она станет через {periods} г.? Ответ дай в рублях, округли '+('до целых.' if places==0 else 'до сотых.')
                value=rounded(initial*pq**periods,places);plan=[rf'Найди множитель одного года: $q=1'+('+' if growth else '-')+rf'\dfrac{{{rate}}}{{100}}$.',rf'От начального момента прошло {periods} полных лет. Вычисли ${initial}\cdot q^{{{periods}}}$. Не используй здесь степень на один меньше.','Округляй только конечный результат до указанного разряда.']
            add('6.3.1.percent',level,i,text,value,plan,'percent',initial=initial,q=pq,n=periods,places=places)
            sq=F(1) if level==1 and i%4==0 else q;total=sum((b*sq**j for j in range(gn)),F(0))
            add('6.3.2.s1',level,i,rf'В геометрической прогрессии $b_1={fmt(b)}$, $q={fmt(sq)}$. Найди сумму первых ${gn}$ членов.',total,
                ([r'Если $q=1$, все члены равны первому: $S_n=nb_1$.',rf'Умножь ${gn}\cdot({fmt(b)})$.'] if sq==1 else [r'Для $q\ne1$ сумма первых n членов равна $S_n=b_1\dfrac{q^n-1}{q-1}$. В сумме степень n, а не n−1.',rf'Подставь $({fmt(b)})\cdot\dfrac{{({fmt(sq)})^{{{gn}}}-1}}{{({fmt(sq)})-1}}$. Вычисли степень, разности и дробь по порядку.']),'sum',b=b,q=sq,n=gn)
            first=2+i;gq=2+i%2;days=3+i%4+level-1
            if level==3:gq=F(3,2);first*=2**(days-1)
            text=f'Количество сообщений в первый день — {first}. Каждый следующий день отправляли в {fmt(gq)} раза больше сообщений, чем в предыдущий. Сколько сообщений отправили за весь период, если число дней — {days}?' 
            # Fractions in running text are rendered in math delimiters.
            text=text.replace(f'в {fmt(gq)} раза',f'в ${fmt(gq)}$ раза')
            value=sum((first*gq**j for j in range(days)),F(0))
            add('6.3.2.s2',level,i,text,value,[f'Нужно общее количество за {days} дней: сумма, а не количество только за последний день.',rf'Первый член ${first}$, знаменатель ${fmt(gq)}$. Используй $S={first}\cdot\dfrac{{({fmt(gq)})^{{{days}}}-1}}{{({fmt(gq)})-1}}$.'],'sum_context',b=first,q=gq,n=days)
            height=F((i+2)*2**(4+i%3));hq=F(1,2);limit=height/2**(2+i%3);j=1
            while height*hq**(j-1)>=limit:j+=1
            if level==1:
                text=rf'Первый член геометрической прогрессии равен ${fmt(height)}$, знаменатель $q=\dfrac12$. Какой член впервые станет строго меньше ${fmt(limit)}$? Запиши его номер.'
                threshold=limit
            else:
                height*=100;threshold=limit*100
                text=rf'При первом отскоке мяч поднялся на ${fmt(height/100)}$ м. Каждый следующий отскок вдвое ниже предыдущего. При каком по счёту отскоке высота впервые станет меньше ${fmt(threshold)}$ см?'
                if level==3:
                    threshold+=1;j=1
                    while height*hq**(j-1)>=threshold:j+=1
                    text=rf'При первом отскоке мяч поднялся на ${fmt(height/100)}$ м. Каждый следующий отскок вдвое ниже предыдущего. При каком по счёту отскоке высота впервые станет меньше ${fmt(threshold)}$ см?'
            add('6.3.1.threshold',level,i,text,j,
                (['Сначала переведи высоту первого отскока из метров в сантиметры: умножь на 100.'] if level>1 else [])+[r'Первому члену или отскоку соответствует номер 1. Деление высоты пополам увеличивает номер на один.',r'Сравнивай каждую высоту с границей. При строгом «меньше» равенство ещё не подходит. Остановись на первом подходящем члене.'],'threshold',b=height,q=hq,limit=threshold)
            if level==3:
                initial=2+i;factor=2+i%2;boundary=100+25*i;count=1;acc=F(initial)
                while acc<=boundary:
                    count+=1;acc+=initial*factor**(count-1)
                text=f'Количество сообщений в первый день — {initial}. Каждый следующий день отправляли в {factor} раза больше, чем в предыдущий. За сколько дней общее количество отправленных сообщений впервые превысит {boundary}?' 
                add('6.3.1.threshold',level,i+20,text,count,
                    [f'Нужно сравнивать с {boundary} сумму сообщений за все дни, а не число за последний день.',f'Начни с первого дня. Для каждого следующего дня умножай число сообщений предыдущего дня на {factor} и прибавляй к накопленной сумме.',f'Считай дни до первого строгого превышения {boundary}. Проверь, что сумма за предыдущее число дней ещё не превышает границу.'],'cumulative_threshold',b=initial,q=factor,limit=boundary)
            initial=4+i;factor=2+i%2;t1=2+i%3;t2=1+level
            value=F(initial)*factor**t1/2*factor**t2
            if level<3:
                text=f'Масса колонии в начале опыта — {initial} мг. Каждые 10 минут масса увеличивается в {factor} раза. Через {10*t1} минут половину колонии удалили. Оставшаяся колония продолжила расти с тем же множителем. Какой стала масса через {10*(t1+t2)} минут после начала опыта? Ответ дай в миллиграммах.'
                plan=[f'До удаления прошло ${10*t1}:10$ периодов. Умножь начальную массу на множитель в этой степени.',f'Удали половину: раздели полученную массу на 2. Затем посчитай оставшиеся периоды: $({10*(t1+t2)}-{10*t1}):10$.',f'Умножь оставшуюся массу на ${factor}$ в степени, равной числу оставшихся периодов.'];family='intervention'
            else:
                initial=1000+100*i;deposit=100+10*i;rates=[F(11,10),F(9,10),F(6,5)];value=F(initial)
                for r in rates:value=value*r+deposit
                value=rounded(value,2)
                text=f'Вклад составил {initial} руб. В конце первого месяца сумма увеличилась на 10%, второго — уменьшилась на 10%, третьего — увеличилась на 20%. После каждого изменения на счёт добавляли {deposit} руб. Какая сумма стала на счёте после третьего пополнения? Округли до сотых рубля.'
                plan=[r'Проценты каждый раз относятся к текущей сумме. Множители месяцев: $1+10:100$, $1-10:100$, $1+20:100$.',f'В каждом месяце сначала умножай текущую сумму на множитель, затем прибавляй {deposit} руб. Повтори по порядку для трёх месяцев.',r'Из-за пополнений и разных процентов вся последовательность не является геометрической прогрессией. Считай по этапам; округли только конечную сумму.'];family='changing_rates'
            add('6.3.2.s4',level,i,text,value,plan,family,initial=initial,factor=factor,t1=t1,t2=t2)


def rank(card,previous,pool):
    return (sum(c.get('progression_family')==card['progression_family'] for c in previous[-4:]),
            sum(c['answer']==card['answer'] for c in previous[-6:]))
