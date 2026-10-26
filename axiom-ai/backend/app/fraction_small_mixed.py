"""Small entry problems for mixed multiplication and division."""
from fractions import Fraction as F
from copy import deepcopy
from itertools import product
from math import gcd

def enrich(cards):
    for sid,operator in [('mixed_multiplication',r'\cdot'),('mixed_division',':')]:
        bases=[c for c in cards.values() if 6 in c['oge_task_numbers'] and c['skill_id']==sid and c['difficulty']==1]
        if not bases:continue
        for c in bases:c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=6]
        options=[(n,d) for d in (2,3,4,5) for n in range(1,d) if gcd(n,d)==1]
        for i,((a,b),(c,d)) in enumerate(product(options,repeat=2)):
            x,y=1+F(a,b),1+F(c,d);q=x*y if sid=='mixed_multiplication' else x/y
            ident=f'kb:{bases[0]["subtopic_id"]}:small-{sid}-{i}'
            card=deepcopy(bases[0]);card.update(id=ident,bank_task_id=ident,oge_task_numbers=[6],statement=rf'Вычисли $1\dfrac{{{a}}}{{{b}}}{operator}1\dfrac{{{c}}}{{{d}}}$.',answer=str(q),requires_solution=False,solution='')
            cards[ident]=card
