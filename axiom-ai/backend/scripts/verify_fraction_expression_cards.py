"""Parse nested LaTeX fraction bars and verify the new arithmetic cards from conditions."""
import json
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT,evaluate,numbers
from verify_fraction_addition_cards import reduced


def parse_latex(text):
    def arg(i):
        while i<len(text) and text[i].isspace():i+=1
        assert i<len(text)
        if text[i]=='{':
            value,j=seq(i+1,'}')
            return value,j
        if text[i]=='\\':
            return command(i)
        assert text[i].isdigit(),text[i:]
        return text[i],i+1
    def command(i):
        for name in ('\\dfrac','\\frac'):
            if text.startswith(name,i):
                numerator,j=arg(i+len(name));denominator,j=arg(j)
                return f'(({numerator})/({denominator}))',j
        for name,replacement in [('\\cdot','*'),('\\left',''),('\\right',''),('\\,','')]:
            if text.startswith(name,i):return replacement,i+len(name)
        raise ValueError('Unsupported LaTeX: '+text[i:])
    def seq(i,stop=None):
        out=[]
        while i<len(text):
            c=text[i]
            if stop and c==stop:return ''.join(out),i+1
            if c=='\\':value,i=command(i);out.append(value)
            elif c=='{':value,i=seq(i+1,'}');out.append('('+value+')')
            elif c.isspace():i+=1
            else:out.append('/' if c==':' else c);i+=1
        assert stop is None,'Unclosed LaTeX group'
        return ''.join(out),i
    result,end=seq(0)
    assert end==len(text)
    return result


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.2.6')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/fraction_expressions_batch_21.json').read_text())
    for case in cases:
        card=cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        block=re.findall(r'\$(.*?)\$',card['statement'])[0]
        expected=evaluate(parse_latex(block),F(0))
        assert expected==evaluate(case['expression'],F(0))
        assert numbers(card['answer'])=={expected} and reduced(card['answer']),card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert numbers(wrong['answer'])!={expected} or not reduced(wrong['answer'])
    assert evaluate(parse_latex(r'\dfrac{\dfrac12+\dfrac14}{\dfrac34}'),F(0))==1
    assert evaluate(parse_latex(r'\dfrac12:\dfrac13:\dfrac34'),F(0))==2
    assert evaluate(parse_latex(r'\dfrac12:(\dfrac13:\dfrac34)'),F(0))==F(9,8)
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    for card in sub['assessment_pool']:
        assert card['diagnostic']['isolates']==card['skill_id'],card['id']
    print('OK: 19 fraction-expression cards, nested fraction bars, operation order, reduction and diagnostics verified.')


if __name__=='__main__':
    main()
