/**
 * Ключ повтора ответа (гипотеза E3, docs/qa/e3-answers-bad-network.md).
 *
 * При обрыве ответ может дойти до сервера, а ответ сервера — нет. Ученик жмёт ещё раз или обновляет страницу —
 * без ключа сервер записал бы попытку второй раз. Поэтому последний ответ на задание живёт в sessionStorage вкладки
 * (переживает перезагрузку) вместе с ключом: тот же ответ на то же задание уходит с тем же ключом, и сервер
 * возвращает сохранённый результат. Новый ключ — только для другого ответа.
 *
 * Ключ не стирается и после ответа сервера: на медленной связи старая страница живёт ещё секунды после «обновить»,
 * ответ успевает прийти — и стёр бы ключ раньше, чем ученик отправит тот же ответ со свежей страницы (замер E3).
 * Тот же ответ на то же задание и так дал бы тот же вердикт; сервер хранит ключи сутки.
 * Без sessionStorage (приватный режим) ключ живёт до перезагрузки — как минимум повтор нажатия защищён.
 */

type Pending = { answer: string; variant: string; key: string };

const memory = new Map<string, Pending>();

function newKey(): string {
  const c = globalThis.crypto;
  if (typeof c?.randomUUID === "function") return c.randomUUID();   // только на https — на проде он есть
  const b = c.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;   // UUID v4
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

function read(slot: string): Pending | undefined {
  try {
    const raw = sessionStorage.getItem(slot);
    if (raw) return JSON.parse(raw) as Pending;
  } catch {
    // нет sessionStorage или запись испорчена — берём из памяти
  }
  return memory.get(slot);
}

/** Ключ для отправки ответа: прежний, если на это задание уже отправляли ровно этот ответ. */
export function answerKey(scope: string, taskId: string, answer: string, variant = ""): string {
  const slot = `axiom:answer-key:${scope}:${taskId}`;
  const prev = read(slot);
  if (prev && prev.answer === answer && prev.variant === variant) return prev.key;
  const next: Pending = { answer, variant, key: newKey() };
  memory.set(slot, next);
  try {
    sessionStorage.setItem(slot, JSON.stringify(next));
  } catch {
    // приватный режим — хватит памяти
  }
  return next.key;
}
