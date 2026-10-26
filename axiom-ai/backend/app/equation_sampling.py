"""Varied equation practice: case spacing and answer/structure diversity."""
import hashlib
from copy import deepcopy
import re
from .equation_math import answer_values,text_class

REVISION='equations-variety-v3-informal'

def signature(card):
    try:return tuple(sorted(str(v) for v in answer_values(card['answer'])))
    except (ValueError,SyntaxError,TypeError):return (text_class(card['answer']),)

def special(card):
    return card.get('equation_mode','roots')=='roots' and signature(card) in (('0',),('none',),('all',))

def shape(card):
    eq=card.get('equation') or card['statement']
    return re.sub(r'\d+(?:[.,]\d+)?','#',eq).replace(' ','')

def case_pool(pool,history):
    if not any(special(c) for c in pool) or not any(not special(c) for c in pool):return pool
    previous=[c for c in history if 9 in c['oge_task_numbers']][-8:]
    gap=next((i for i,c in enumerate(reversed(previous)) if special(c)),len(previous))
    return [c for c in pool if special(c)==(gap>=4)]


def rank(card,history,pool):
    previous=[c for c in history if 9 in c['oge_task_numbers']][-8:]
    recent=[signature(c) for c in previous]
    # One exceptional case after about four ordinary tasks, never a block.
    gap=next((i for i,c in enumerate(reversed(previous)) if special(c)),len(previous))
    due=gap>=4 and any(special(c) for c in pool)
    case_penalty=int(special(card)!=due) if any(not special(c) for c in pool) else 0
    sig=signature(card)
    seed='|'.join(c['id'] for c in previous)+'|'+card['id']
    tie=hashlib.sha256(seed.encode()).hexdigest()
    return (case_penalty,int(bool(recent) and sig==recent[-1]),recent[-3:].count(sig),sum(shape(card)==shape(c) for c in previous[-2:]),tie)

def enrich(cards):
    """Add new IDs; keep every existing ID and answer valid for saved work."""
    source=[c for c in cards.values() if c.get('equation_variant')]
    templates={c['skill_id']:c for c in source}
    from .equation_variants import LINEAR
    from .equation_math import roots
    import sympy as s
    for sid in LINEAR+['3.2.1.s2','3.2.1.s4','3.2.2.s2','3.2.3.s2']:
        template=templates[sid]
        for level in (1,2,3):
            values=[]
            if sid.startswith('3.1.') and sid!='3.1.2.s4':
                if sid=='3.1.2.s3':
                    # Distinguish ordinary equations from identities and contradictions.
                    values=[f'{a}(x + {b}) = {a+1}x + {a*b-r}' for a in (2,3) for b in (1,2) for r in (-3,-1,2,4)]
                elif sid=='3.1.1.s1':
                    values=[f'x - {b} = {r-b}' for b in (2,3,5) for r in (-7,-5,-3,0,2,4,6,8)]
                    values += [f'-{a}x = {-a*r}' for a in (2,3,4) for r in (-5,-2,0,3,7)]
                else:
                    # Existing forms at the same level, with a zero solution as
                    # an occasional case; ordinary answers remain the majority.
                    values=[f'{a}x + {b} = {b}' for a in (2,3,4) for b in (1,3,5)] if sid=='3.1.1.s3' else []
                    if sid=='3.1.1.s2':values=[f'{a}(x + {b}) = {a*b}' for a in (2,3) for b in (1,2,4)]
                    elif sid=='3.1.2.s1':values=[f'{a}(x + {b}) + x = {a*b}' for a in (2,3) for b in (1,2,4)]
                    elif sid=='3.1.1.s4':values=[rf'\frac{{{a}x}}{{{d}}} + {b} = {b}' for a in (2,3) for d in (2,3) for b in (1,4)]
                    elif sid=='3.1.2.s2':values=[rf'\frac{{x + {b}}}{{{d}}} = \frac{{{b}}}{{{d}}}' for d in (2,3,4) for b in (1,2,5)]
            elif sid in ('3.2.1.s2','3.2.1.s4'):
                values=[f'x^2 = {k*k}' for k in range(1,10)]
                values += [f'{a}x^2 = 0' for a in (1,2,3,-2)]
                values += [f'{a}x^2 + {a*k*k} = 0' for a in (1,2) for k in (1,2,3)]
            elif sid=='3.2.2.s2':
                values=[f'x^2 + {b}x = 0' for b in (-5,-3,2,4)]
                values += [f'x^2 + {2*b}x + {b*b+1} = 0' for b in (1,2,3)]
            elif sid=='3.2.3.s2':values=[f'x^2 + {b}x = 0' for b in (-5,-3,2,4)]
            for index,eq in enumerate(values,1):
                result=roots(eq)
                answer='любое число' if result=='all' else 'корней нет' if not result else '; '.join(s.latex(v) for v in result)
                card=deepcopy(template);ident=f'kb:equations-mix-v2:{sid}:{level}:{index}'
                card.update(id=ident,bank_task_id=ident,difficulty=level,statement=f'Реши уравнение ${eq}$.',equation=eq,answer=answer,equation_mode='roots',candidate=None,equation_variant=2)
                cards[ident]=card
    informal={'решите':'реши','найдите':'найди','составьте':'составь','запишите':'запиши','проверьте':'проверь','приведите':'приведи','определите':'определи','подберите':'подбери','убедитесь':'убедись','укажите':'укажи','вычислите':'вычисли','упростите':'упрости'}
    pattern=re.compile(r'\b('+'|'.join(informal)+r')\b',re.I)
    def address(match):
        word=match.group();value=informal[word.lower()]
        return value.capitalize() if word[0].isupper() else value
    for c in cards.values():
        if 9 in c['oge_task_numbers']:
            c['practice_revision']=REVISION
            c['statement']=pattern.sub(address,c['statement'])
