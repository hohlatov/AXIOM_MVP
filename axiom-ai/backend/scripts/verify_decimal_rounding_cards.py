"""Verify direct school rounding with two exact implementations and required precision."""
import json
import math
from decimal import Decimal,ROUND_HALF_UP
from fractions import Fraction as F

from verify_authored_equations import ROOT,numbers


def rounded(value,places):
    value=F(value);assert value>=0
    scale=10**places
    return F(math.floor(value*scale+F(1,2)),scale)


def fixed(value,places):
    return str(Decimal(value).quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP))


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.2')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_rounding_batch_23.json').read_text())
    for case in cases:
        card,m=cards[case['id']],case['model'];mode=m['mode']
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        if mode=='place':
            places=len(m['result'].split('.')[1]) if '.' in m['result'] else 0
            assert fixed(m['value'],places)==m['result']
            assert rounded(m['value'],places)==F(m['result'])
            expected={0:'до целых',1:'до десятых',2:'до сотых',3:'до тысячных'}[places]
            assert card['answer']==expected
        else:
            result=rounded(m['value'],m['places'])
            assert result==F(fixed(m['value'],m['places']))
            expected=result if mode=='round' else abs(result-F(m['value']))
            assert numbers(card['answer'])=={expected}
            if mode=='round':
                raw=card['answer'].replace('$','').replace('{,}','.')
                assert raw==fixed(m['value'],m['places']),card['id']
            else:
                assert expected<=F(1,2*10**m['places'])
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert wrong['answer']!=expected if isinstance(expected,str) else numbers(wrong['answer'])!={expected}
    old_rounds={'E-1.3.2-01':('17.62',0),'E-1.3.2-02':('3.4749',2),'A-1.3.2-01':('249.5',0),'A-1.3.2-02':('0.9651',1)}
    for ident,(value,places) in old_rounds.items():
        assert numbers(cards[ident]['answer'])=={rounded(value,places)}
    for ident,value,places in [('E-1.3.2-04','12.48',1),('A-1.3.2-04','7.349',1)]:
        assert numbers(cards[ident]['answer'])=={abs(F(value)-rounded(value,places))}
    assert fixed('0.0538',3)=='0.054' and cards['E-1.3.2-03']['answer']=='до тысячных'
    assert fixed('5.8163',2)=='5.82' and cards['A-1.3.2-03']['answer']=='до сотых'
    assert cards['E-1.3.2-05']['answer']==r'$8{,}5 \le a < 9{,}5$'
    assert rounded('8.5',0)==9 and rounded('9.5',0)==10
    assert rounded(F('9.5')-F(1,10**6),0)==9
    assert numbers(cards['A-1.3.2-05']['answer'])=={F('2.35')}
    assert rounded('2.35',1)==F('2.4') and rounded('2.45',1)==F('2.5')
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing rounding answers; exact ties, carry, precision and error verified.')


if __name__=='__main__':
    main()
