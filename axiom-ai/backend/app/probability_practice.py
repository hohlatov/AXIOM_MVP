"""Verified, varied probability cards; the OGE variant bank is never modified."""
from fractions import Fraction as F

REVISION='probability-path-v4-sectors'
STAGES=[('9.3.1.s2','Все исходы'),('9.3.1.s1','Нужные исходы'),('9.3.1.s3','Вероятность'),('9.3.1.s4','Противоположное событие'),('9.3.2.s1','Частота события'),('9.3.1.s5','Два опыта'),('9.3.1.s6','Независимые события'),('9.3.1.s7','Сложение вероятностей'),('9.3.1.s8','Диаграммы событий'),('9.3.1.s9','Дерево вероятностей')]

def dec(v):return str(float(v)).rstrip('0').rstrip('.').replace('.',',') if v else '0'
def frac(a,b):return rf'\dfrac{{{a}}}{{{b}}}'

def add_variants(cards):
    # Old broad tags mix statistics, counting and advanced probability. Keep the
    # cards available elsewhere, but serve this route's deliberately graded set.
    for c in cards.values():
        if 10 in c['oge_task_numbers']:c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=10]
    def add(sid,level,i,text,value,steps,**extra):
        if any(c.get('skill_id')==sid and c.get('difficulty')==level and c.get('statement')==text and c.get('diagram')==extra.get('diagram') for c in cards.values()):return
        sub='9.3.2' if sid.startswith('9.3.2') else '9.3.1'
        ident=f'kb:{sub}:P10-{sid.rsplit(".",1)[-1]}-{level}-{str(i).zfill(2)}'
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic='Вероятность',subtopic='Частота события' if sub=='9.3.2' else 'Классическая вероятность',subtopic_id=sub,skill_id=sid,skill=dict(STAGES)[sid],difficulty=level,statement=text,answer=str(value),solution='; '.join(steps),requires_solution=False,requires_graph=False,graph_spec=None,workspace_type='short',answer_type='number',oge_task_numbers=[10],practice_revision=REVISION,probability_plan=steps,**extra)
    for i in range(12):
        a=3+i%7;b=2+(i*3)%8;c=1+i%4;total=a+b+c
        context=[('шары','красных','синих','белых','красный шар'),('карточки','зелёных','жёлтых','белых','зелёную карточку'),('маркеры','синих','чёрных','красных','синий маркер')][i%3]
        noun,ca,cb,cc,wanted=context
        inventory=f'В коробке лежат {noun}. {ca.capitalize()} — ${a}$, {cb} — ${b}$, {cc} — ${c}$. Наугад выбирают один предмет; все предметы равновероятны.'
        add('9.3.1.s2',1,i,inventory+' Сколько всего возможных исходов — отдельных предметов?',total,[f'Исход — один выбранный предмет, а не его цвет. Предметы одного цвета тоже считаются отдельно.',f'Сложи количество предметов всех цветов: ${a}+{b}+{c}$.'])
        n=12+i;k=2+i%4
        fav=n//k
        add('9.3.1.s1',1,i,f'На карточках числа от $1$ до ${n}$. Сколько карточек подходят под условие «число делится на ${k}$ без остатка»?',fav,[f'Начни с ${k}$: это первое подходящее число.',f'Прибавляй по ${k}$, пока числа не превысят ${n}$. Посчитай записанные числа; каждую карточку учитывай один раз.'])
        for level in (1,2,3):
            if level==1:
                text=f'Всего равновозможных исходов — ${total}$. Событию $A$ соответствуют ${a}$ из них. Найди вероятность $A$.';top=str(a);bottom=str(total)
            elif level==2:
                text=inventory+f' Найди вероятность выбрать {wanted}.';top=str(a);bottom=f'{a}+{b}+{c}'
            else:
                text=f'Карточки с числами от $1$ до ${n}$ перемешали. Выбирают одну наугад. Найди вероятность, что число делится на ${k}$ без остатка.';top='m';bottom=str(n)
            steps=([f'Выпиши числа от $1$ до ${n}$, которые делятся на ${k}$. Обозначь их количество $m$.'] if level==3 else [f'Всего исходов ${total}$, из них нужны ${a}$.' if level==1 else f'Для события «выбрать {wanted}» считай только предметы этого цвета: их ${a}$. Всего предметов: ${bottom}$.'])+[f'Раздели число подходящих исходов на число всех: ${frac(top,bottom)}$. Все исходы равновозможны, поэтому можно использовать это отношение.','Выполни деление сам. Ответ можно записать обычной или десятичной дробью.']
            add('9.3.1.s3',level,i,text,F(a,total) if level<3 else F(fav,n),steps)
            p=F(7+i*3,100)
            if level==1:
                text=f'Вероятность того, что '+(['автобус опоздает','лампа окажется неисправной','заказ задержится'][i%3])+f', равна ${dec(p)}$. Найди вероятность противоположного события.'
                value=1-p;steps=['Одно из двух событий обязательно произойдёт: исходное или противоположное. Вместе их вероятности дают $1$.',f'Поэтому вычти известную вероятность из единицы: $1-{dec(p)}$. Вычисли разность сам.']
            else:
                total_expr=f'{a}+{b}' if level==2 else f'{a}+{b}+{c}'
                text=(f'В коробке красных шаров — ${a}$, синих — ${b}$. Каждый шар равновероятно может быть выбран. Найди вероятность выбрать не красный шар.' if level==2 else inventory+f' Найди вероятность выбрать не {wanted}.')
                value=F(b,a+b) if level==2 else F(b+c,total)
                steps=[f'Удобнее сначала рассмотреть противоположное событие: выбрать предмет первого цвета. Их ${a}$. Всего предметов: ${total_expr}$.',f'Раздели число предметов первого цвета на число всех: ${frac(a,total_expr)}$. Затем вычти эту вероятность из $1$: нужен любой другой цвет.']
            add('9.3.1.s4',level,i,text,value,steps)
            trials=(20+i*5)*(1 if level==1 else 2);hits=5+i*2
            if level==1:text=f'Всего бросков мяча — ${trials}$. Попаданий в корзину — ${hits}$. Найди относительную частоту попаданий.'
            elif level==2:text=f'Из ${trials}$ проверенных изделий ${trials-hits}$ исправны. Найди относительную частоту неисправных изделий.'
            else:text=f'В первый день было ${trials}$ попыток и ${hits}$ попаданий, во второй — ${trials+10}$ попыток и ${hits+3}$ попаданий. Найди частоту попаданий за оба дня вместе.'
            top=str(hits) if level==1 else f'{trials}-({trials-hits})' if level==2 else f'{hits}+{hits+3}'
            bottom=str(trials) if level<3 else f'{trials}+{trials+10}'
            add('9.3.2.s1',level,i,text,F(hits,trials) if level<3 else F(hits*2+3,trials*2+10),[f'Посчитай нужные события: ${top}$. '+('Нужны неисправные, поэтому вычитаем исправные из всех.' if level==2 else 'Учитывай только попадания.'),f'Раздели это количество на число всех попыток: ${frac(top,bottom)}$. Это доля нужных событий среди всех наблюдений.'])
            sides=3+i%4;target=2+i%(2*sides-1)
            if level==1:
                text=f'Симметричную монету бросают дважды. Найди вероятность, что '+(['оба раза выпадет орёл','ровно один раз выпадет орёл','ни разу не выпадет орёл'][i%3])+'.'
                # Six distinct question forms instead of twelve duplicate cards.
                if i>=3:
                    spins=3;want=i%4;text=f'Симметричную монету бросают трижды. Найди вероятность, что орёл выпадет ровно ${want}$ раз.';from math import comb
                    value=F(comb(3,want),8)
                else:spins=2;value=F(2 if i%3==1 else 1,4)
                steps=[f'Выпиши все последовательности из ${spins}$ бросков. На каждом месте могут быть О (орёл) или Р (решка). Порядок важен: ОР и РО — разные исходы.','Отметь последовательности, где орёл выпал нужное число раз. Раздели число отмеченных на число всех последовательностей.']
                continue_coin=i>=7
            elif level==2:
                text=f'Запускают две независимые одинаковые рулетки. Их секторы равны по размеру и пронумерованы от $1$ до ${sides}$. Найди вероятность, что сумма двух выпавших чисел равна ${target}$.'
                value=F(sum(x+y==target for x in range(1,sides+1) for y in range(1,sides+1)),sides*sides);steps=[f'Запиши пары результатов. Для каждого числа первой рулетки количество результатов второй — ${sides}$: всего ${sides}\\times {sides}$ равновозможных пар.',f'Отметь пары с суммой ${target}$. Пары с переставленными разными числами считай отдельно.','Раздели число отмеченных пар на общее число пар.']
            else:
                threshold=1+i%4;text=f'Обычный симметричный кубик бросают дважды независимо. Найди вероятность, что хотя бы один раз выпадет число больше ${threshold}$.';value=1-F(threshold,6)**2;steps=[f'Удобнее сначала найти противоположное событие: оба числа не больше ${threshold}$. При одном броске его вероятность ${frac(threshold,6)}$.','Для двух независимых бросков перемножь эту вероятность саму на себя. Затем вычти полученную вероятность из $1$: останется случай «хотя бы один раз».']
            if not(level==1 and continue_coin):add('9.3.1.s5',level,i,text,value,steps)
            p=F(2+i%6,10);q=F(1+(i*3)%7,10);r=F(1+i%3,10)
            text=f'Вероятность попадания первого стрелка ${dec(p)}$, второго — ${dec(q)}$. Стрелки делают по одному независимому выстрелу. Найди вероятность, что '+('оба попадут.' if level==1 else 'первый попадёт, а второй промахнётся.' if level==2 else 'хотя бы один попадёт.')
            value=p*q if level==1 else p*(1-q) if level==2 else 1-(1-p)*(1-q)
            steps=[('Нужны оба попадания. Вероятности уже даны.' if level==1 else f'Найди вероятность промаха второго: $1-{dec(q)}$.' if level==2 else f'Сначала рассмотри два промаха. Их вероятности: $1-{dec(p)}$ и $1-{dec(q)}$.'),'Независимость означает: результат одного не меняет вероятность другого. Для нужного сочетания перемножь вероятности двух результатов.']
            if level==3:steps+=['Вычти вероятность двух промахов из $1$. Так останутся все случаи, где есть хотя бы одно попадание.']
            add('9.3.1.s6',level,i,text,value,steps)
            # Compatible probabilities: p+q-overlap <= 1, overlap <= p,q.
            p=F(20+i,100);q=F(30+i*2,100);overlap=F(5+i%8,100)
            text=f'Даны события $A$ и $B$: $P(A)={dec(p)}$, $P(B)={dec(q)}$.'+(' Они несовместны: вместе произойти не могут.' if level==1 else f' Вероятность, что произойдут оба, $P(A\\cap B)={dec(overlap)}$.')+(' Найди вероятность, что произойдёт хотя бы одно из них.' if level<3 else ' Найди вероятность, что не произойдёт ни одно из них.')
            expression=f'{dec(p)}+{dec(q)}'+('' if level==1 else f'-{dec(overlap)}')
            value=p+q if level==1 else p+q-overlap if level==2 else 1-(p+q-overlap)
            steps=[f'Для события «хотя бы одно» сложи вероятности: ${dec(p)}+{dec(q)}$. '+('Общих случаев нет, поэтому вычитать ничего не нужно.' if level==1 else f'Но общие случаи посчитаны дважды. Вычти ${dec(overlap)}$ один раз.')]
            steps+=['Вычти найденную вероятность хотя бы одного события из $1$: нужны случаи без обоих событий.'] if level==3 else ['Выполни действия сам. «Хотя бы одно» включает и случай, когда произошли оба события.']
            add('9.3.1.s7',level,i,text,value,steps)
            regs=[a,b,c,2+i%5];names=['A_only','intersection','B_only','outside'];coords=[(165,150),(260,150),(355,150),(455,245)]
            diagram={'type':'euler','mode':'counts','universe':{'width':520,'height':300,'label':'Ω'},'circles':[{'id':'A','label':'A','cx':210,'cy':145,'r':90},{'id':'B','label':'B','cx':310,'cy':145,'r':90}],'regions':{name:{'value':val,'x':xy[0],'y':xy[1]} for name,val,xy in zip(names,regs,coords)}}
            choices=[('события A (внутри круга A)',[0,1]),('события B (внутри круга B)',[1,2])] if level==1 else [('A и B одновременно (пересечение кругов)',[1]),('A или B, включая их пересечение',[0,1,2]),('только A, без B',[0])] if level==2 else [('не A',[2,3]),('A или не B',[0,1,3]),('не A или B',[1,2,3])]
            goal,indices=choices[i%len(choices)];top='+'.join(str(regs[j]) for j in indices);bottom='+'.join(map(str,regs))
            add('9.3.1.s8',level,i,f'На диаграмме указано количество равновозможных исходов в каждой области. Найди вероятность {goal}.',F(sum(regs[j] for j in indices),sum(regs)),[f'Отметь области для условия «{goal}». В них указаны числа: ${top}$. Общую область учитывай один раз.',f'Для числа всех исходов сложи все четыре области, включая область вне кругов: ${bottom}$.',f'Раздели число выбранных исходов на число всех: ${frac(top,bottom)}$. Выполни действия сам.'],diagram=diagram)
            p=F(2+i%6,10);q=F(1+(i*3)%7,10);r=F(1+(i*2)%8,10)
            nodes=[{'id':id,'label':label,'x':x,'y':y} for id,label,x,y in [('start','Начало',85,165),('A','A',245,90),('notA','не A',245,255),('AB','B',440,35),('AnotB','не B',440,135),('notAB','B',440,225),('notAnotB','не B',440,325)]]
            edges=[{'from':u,'to':v,'probability':dec(prob)} for u,v,prob in [('start','A',p),('start','notA',1-p),('A','AB',q),('A','AnotB',1-q),('notA','notAB',r),('notA','notAnotB',1-r)]]
            goal='A и B' if level==1 else 'B' if level==2 else 'A или B (хотя бы одно)'
            value=p*q if level==1 else p*q+(1-p)*r if level==2 else p+(1-p)*r
            products=[f'{dec(p)}\\times {dec(q)}',f'{dec(p)}\\times {dec(1-q)}',f'{dec(1-p)}\\times {dec(r)}']
            chosen=[products[0]] if level==1 else [products[0],products[2]] if level==2 else products
            steps=[('Выбери путь «Начало → A → B».' if level==1 else 'К B ведут два разных пути: через A и через «не A».' if level==2 else 'Для «A или B» выбери три пути: A → B, A → не B и не A → B.'),
                   'Вдоль каждого пути вероятности перемножаются: '+', '.join('$'+v+'$' for v in chosen)+'. Число на второй ветке — вероятность при результате первой ветки.']
            if level>1:steps+=['Вычисли произведения сам. Затем сложи вероятности выбранных путей: они не могут произойти одновременно. Каждый путь учитывай один раз.']
            add('9.3.1.s9',level,i,f'На дереве подписаны вероятности веток. Найди вероятность события «{goal}».',value,steps,diagram={'type':'probability_tree','nodes':nodes,'edges':edges})

    from .probability_contexts import add_contexts
    # Keep v1 identifiers and answers valid for saved sessions, while replacing
    # the abstract single-template introductions in the selectable pool.
    for c in cards.values():
        if 10 in c['oge_task_numbers']:
            c['probability_family']='boxes' if c['skill_id']=='9.3.1.s2' else 'numbers' if c['skill_id']=='9.3.1.s1' else 'legacy'
            if c['skill_id'] in ('9.3.1.s1','9.3.1.s3') and c['difficulty']==1:c['probability_enabled']=False
    add_contexts(add)
    # The figures keep their verified counts and branch probabilities. Legends
    # turn A/B into visible situations without changing the mathematics.
    from copy import deepcopy
    originals=[c for c in cards.values() if 10 in c['oge_task_numbers'] and c.get('diagram')]
    for c in originals:
        legends=[('school','A — ходит на футбол, B — на плавание. Случайно выбирают ученика.'),('books','A — книга о животных, B — книга с иллюстрациями. Случайно выбирают книгу.')] if c['diagram']['type']=='euler' else [('boxes','Сначала выбирают коробку, потом шар из неё. A — первая коробка, не A — вторая. B — красный шар, не B — синий.'),('lamps','Сначала выбирают фабрику, потом лампу этой фабрики. A — первая фабрика, не A — вторая. B — лампа исправна, не B — неисправна.')]
        for family,legend in legends:
            clone=deepcopy(c);clone['id']=c['id']+'-'+family;clone['bank_task_id']=clone['id'];clone['statement']=legend+' '+c['statement'];clone['probability_family']=family;clone['probability_order']=2
            cards[clone['id']]=clone


def rank(card,previous,pool):
    recent=[c for c in previous[-5:] if c.get('probability_plan')]
    family=card.get('probability_family','legacy')
    return (sum(c.get('probability_family','legacy')==family for c in recent[-3:]),
            sum(c['answer']==card['answer'] for c in recent),
            card.get('probability_order',10),
            sum(c['statement']==card['statement'] and c.get('diagram')==card.get('diagram') for c in previous))
