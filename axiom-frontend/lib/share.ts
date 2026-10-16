/**
 * Карточки «поделиться» (growth-features R6 + A6): /s/<вид>/<значение>, картинка — /s/<вид>/<значение>/card.png.
 *
 * В адресе только числа из фиксированного шаблона — ни имени, ни почты, ни id ученика. Подпись не нужна: карточка —
 * то же, что скриншот, «подделать» её значит просто написать о себе. Необязательный ?r=<код> — приглашение друга (A4).
 *   n/15     — «Задание №15 ОГЭ освоено»
 *   m/18-22  — «Пробник ОГЭ: 18 → 22 балла»
 */
export const MAX_POINTS = 31;

export type ShareCard = {
  kicker: string; headline: string; sub: string; alt: string;
  number?: number; from?: number; to?: number;   // для картинки: стрелку «→» рисуем сами (её нет в подмножествах шрифта)
};

export function points(n: number): string {
  const d = n % 10, dd = n % 100;
  if (d === 1 && dd !== 11) return "балл";
  if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return "балла";
  return "баллов";
}

export function parseShare(kind: string, value: string): ShareCard | null {
  if (kind === "n" && /^\d{1,2}$/.test(value)) {
    const n = Number(value);
    if (n < 1 || n > 25) return null;
    return {
      kicker: "Достижение",
      headline: `Задание №${n} ОГЭ освоено`,
      sub: "Решаю верно и уверенно — готовлюсь к ОГЭ по математике в AXIOM",
      alt: `Задание №${n} ОГЭ по математике освоено`,
      number: n,
    };
  }
  const m = kind === "m" ? /^(\d{1,2})-(\d{1,2})$/.exec(value) : null;
  if (m) {
    const [from, to] = [Number(m[1]), Number(m[2])];
    if (from > MAX_POINTS || to > MAX_POINTS || to <= from) return null;   // делимся только ростом
    return {
      kicker: "Пробник ОГЭ",
      headline: `${from} → ${to} ${points(to)}`,
      sub: `+${to - from} с прошлого пробника — готовлюсь к ОГЭ по математике в AXIOM`,
      alt: `Пробник ОГЭ по математике: было ${from}, стало ${to} из ${MAX_POINTS}`,
      from, to,
    };
  }
  return null;
}

export const sharePath = {
  number: (n: number) => `/s/n/${n}`,
  mock: (from: number, to: number) => `/s/m/${from}-${to}`,
};
