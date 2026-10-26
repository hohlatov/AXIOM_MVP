"""Bounded exact arithmetic and worked steps for authored numeric bank cards."""
import ast
from fractions import Fraction
import re



def canonical(text):
    return re.sub(r'\\{2,}(?=(?:frac|dfrac|sqrt|cdot|times|div|left|right)\b)', lambda _: '\\', str(text or ''))


def expression(text):
    text = canonical(text).strip().strip('$').replace(r'\(', '').replace(r'\)', '')
    text = text.replace('{,}', '.').replace(',', '.').replace('−', '-')
    text = re.sub(r'(\d+)\s*(?=\\(?:dfrac|frac))', r'M(\1,', text)
    # Close mixed-number wrappers immediately after the fraction argument.
    def group(i):
        while i < len(text) and text[i].isspace(): i += 1
        if i >= len(text): raise ValueError('Неполная формула.')
        if text[i] == '{': return scan(i+1, '}')
        if text[i] == '\\': return command(i)
        if text[i].isdigit(): return text[i], i+1
        raise ValueError('Неподдерживаемая формула.')
    def command(i):
        for token in (r'\dfrac', r'\frac'):
            if text.startswith(token, i):
                top, j = group(i+len(token)); bottom, j = group(j)
                return f'F({top},{bottom})', j
        for token, replacement in ((r'\left',''),(r'\right',''),(r'\cdot','*'),(r'\times','*'),(r'\div','/'),(r'\,',''),(r'\;',''),(r'\!','')):
            if text.startswith(token,i): return replacement, i+len(token)
        raise ValueError('Неподдерживаемая команда.')
    def scan(i, stop=None):
        out=[]
        while i<len(text):
            c=text[i]
            if stop and c==stop:return ''.join(out),i+1
            if c=='\\': value,i=command(i);out.append(value)
            elif c=='{':value,i=scan(i+1,'}');out.append('('+value+')')
            elif text.startswith('M(',i):
                match=re.match(r'M\((\d+),',text[i:]);out.append(match[0]);i+=len(match[0])
                value,i=command(i);out.append(value+')')
            else:out.append('/' if c in ':÷' else '*' if c in '×·' else c);i+=1
        if stop:raise ValueError('Незакрытая формула.')
        return ''.join(out),i
    result,_=scan(0)
    # Plain keyboard mixed numbers are accepted too.
    result=re.sub(r'\b(\d+)\s+(\d+)\s*/\s*(\d+)\b',r'M(\1,F(\2,\3))',result)
    result=re.sub(r'(?<=\d)\s*\(', '*(', result)
    result=re.sub(r'\)\s*\(', ')*(', result).replace('^','**')
    if len(result)>1500:raise ValueError('Слишком длинная формула.')
    try:return ast.parse(result.strip(),mode='eval').body
    except (SyntaxError,RecursionError) as exc:raise ValueError('Запиши число или дробь.') from exc


def evaluate(node, depth=0):
    if depth>30:raise ValueError('Слишком длинная формула.')
    walk=lambda n:evaluate(n,depth+1)
    if isinstance(node,ast.Constant) and type(node.value) in (int,float):
        if len(str(node.value))>30:raise ValueError('Слишком большое число.')
        return Fraction(str(node.value))
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
        v=walk(node.operand);return -v if isinstance(node.op,ast.USub) else v
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('F','M') and len(node.args)==2 and not node.keywords:
        a,b=map(walk,node.args)
        if node.func.id=='M':
            value=a+b
            return value
        value=a/b
        if max(value.numerator.bit_length(),value.denominator.bit_length())>4096:raise ValueError('Слишком большое число.')
        return value
    if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow)):
        a,b=walk(node.left),walk(node.right)
        if isinstance(node.op,ast.Add):value=a+b
        elif isinstance(node.op,ast.Sub):value=a-b
        elif isinstance(node.op,ast.Mult):value=a*b
        elif isinstance(node.op,ast.Div):value=a/b
        else:
            if b.denominator!=1 or abs(b)>6:raise ValueError('Неподдерживаемая степень.')
            value=a**int(b)
        if max(value.numerator.bit_length(),value.denominator.bit_length())>4096:raise ValueError('Слишком большое число.')
        return value
    raise ValueError('Запиши число или дробь без букв.')


def number(text):
    node=expression(text)
    def scalar(n,depth=0):
        if depth>30:return False
        if isinstance(n,ast.Constant):return type(n.value) in (int,float)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):return scalar(n.operand,depth+1)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('F','M') and len(n.args)==2 and not n.keywords:
            return all(scalar(a,depth+1) for a in n.args)
        if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div):return scalar(n.left,depth+1) and scalar(n.right,depth+1)
        return False
    if not scalar(node):raise ValueError('Запиши итоговое число или дробь.')
    return evaluate(node)

