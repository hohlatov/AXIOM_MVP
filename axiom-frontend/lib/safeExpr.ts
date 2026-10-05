/**
 * Безопасный вычислитель формул вида «x**2-4» для графиков ассистента.
 *
 * Выражение приходит от модели через внешний сервис — это недоверенный ввод,
 * поэтому никакого eval/new Function: рекурсивный разбор по фиксированной грамматике
 * (числа, x, + - * / ** ^, скобки, несколько функций). Любая неизвестная лексема —
 * отказ (null), график просто не рисуется.
 *
 * Грамматика:  expr  := term (('+'|'-') term)*
 *              term  := unary (('*'|'/') unary)*
 *              unary := ('-'|'+') unary | power
 *              power := atom (('**'|'^') unary)?     — правоассоциативно
 *              atom  := number | 'x' | 'pi' | func '(' expr ')' | '(' expr ')'
 */
const MAX_LENGTH = 200;
const MAX_DEPTH = 40;

const FUNCS: Record<string, (v: number) => number> = {
  abs: Math.abs,
  sqrt: Math.sqrt,
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  ln: Math.log,
  exp: Math.exp,
};

type Token = { t: "num"; v: number } | { t: "id"; v: string } | { t: "op"; v: string };

function tokenize(src: string): Token[] | null {
  const tokens: Token[] = [];
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (c === " ") {
      i++;
    } else if (/[0-9.]/.test(c)) {
      const m = /^(\d+\.?\d*|\.\d+)/.exec(src.slice(i));
      if (!m) return null;
      tokens.push({ t: "num", v: parseFloat(m[0]) });
      i += m[0].length;
    } else if (/[a-z]/i.test(c)) {
      const m = /^[a-z]+/i.exec(src.slice(i))!;
      tokens.push({ t: "id", v: m[0].toLowerCase() });
      i += m[0].length;
    } else if (src.startsWith("**", i)) {
      tokens.push({ t: "op", v: "**" });
      i += 2;
    } else if ("+-*/^()".includes(c)) {
      tokens.push({ t: "op", v: c === "^" ? "**" : c });
      i++;
    } else {
      return null;
    }
  }
  return tokens;
}

type Node = (x: number) => number;

class Parser {
  private pos = 0;
  private depth = 0;
  constructor(private readonly tokens: Token[]) {}

  parse(): Node | null {
    const node = this.expr();
    return node && this.pos === this.tokens.length ? node : null;
  }

  private peek(): Token | undefined {
    return this.tokens[this.pos];
  }

  private isOp(v: string): boolean {
    const t = this.peek();
    return !!t && t.t === "op" && t.v === v;
  }

  private enter(): boolean {
    return ++this.depth <= MAX_DEPTH;
  }

  private expr(): Node | null {
    if (!this.enter()) return null;
    let left = this.term();
    while (left && (this.isOp("+") || this.isOp("-"))) {
      const op = (this.tokens[this.pos++] as { v: string }).v;
      const right = this.term();
      if (!right) return null;
      const l = left;
      left = op === "+" ? (x) => l(x) + right(x) : (x) => l(x) - right(x);
    }
    this.depth--;
    return left;
  }

  private term(): Node | null {
    let left = this.unary();
    while (left && (this.isOp("*") || this.isOp("/"))) {
      const op = (this.tokens[this.pos++] as { v: string }).v;
      const right = this.unary();
      if (!right) return null;
      const l = left;
      left = op === "*" ? (x) => l(x) * right(x) : (x) => l(x) / right(x);
    }
    return left;
  }

  private unary(): Node | null {
    if (!this.enter()) return null;
    let result: Node | null;
    if (this.isOp("-")) {
      this.pos++;
      const inner = this.unary();
      result = inner && ((x) => -inner(x));
    } else if (this.isOp("+")) {
      this.pos++;
      result = this.unary();
    } else {
      result = this.power();
    }
    this.depth--;
    return result;
  }

  private power(): Node | null {
    const base = this.atom();
    if (base && this.isOp("**")) {
      this.pos++;
      const exp = this.unary();
      if (!exp) return null;
      return (x) => Math.pow(base(x), exp(x));
    }
    return base;
  }

  private atom(): Node | null {
    const t = this.tokens[this.pos++];
    if (!t) return null;
    if (t.t === "num") {
      const v = t.v;
      return () => v;
    }
    if (t.t === "id") {
      if (t.v === "x") return (x) => x;
      if (t.v === "pi") return () => Math.PI;
      const fn = FUNCS[t.v];
      if (!fn || !this.isOp("(")) return null;
      this.pos++;
      const arg = this.expr();
      if (!arg || !this.isOp(")")) return null;
      this.pos++;
      return (x) => fn(arg(x));
    }
    if (t.v === "(") {
      const inner = this.expr();
      if (!inner || !this.isOp(")")) return null;
      this.pos++;
      return inner;
    }
    return null;
  }
}

/** Компилирует выражение в функцию от x или возвращает null, если оно не по грамматике. */
export function compileExpr(src: unknown): ((x: number) => number) | null {
  if (typeof src !== "string" || src.length === 0 || src.length > MAX_LENGTH) return null;
  const tokens = tokenize(src);
  if (!tokens) return null;
  return new Parser(tokens).parse();
}
