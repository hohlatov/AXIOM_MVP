/** Типы ответа её движка, которые записываются промежутком или набором чисел: нужны ∞, ∪, скобки и «;». */
const INTERVAL_ANSWERS = new Set(["interval", "number_set"]);

/** Нужны ли кнопки промежутков (∞, ∪, скобки): №13 ОГЭ, ответ-промежуток или набор чисел по типу ответа карточки
 * и любые задания про неравенства и промежутки. */
export function needsIntervalKeys(question: string, ogeNumber?: number | null, answerType?: string | null): boolean {
  return ogeNumber === 13 || INTERVAL_ANSWERS.has(answerType ?? "") || /неравенств|промежут/i.test(question);
}

/** Знаки, которых нет на клавиатуре телефона. Только те, что понимают проверки ответа (наша answer_check.py и движок
 * Валентины): ∞, ∪, скобки промежутков, «;» между числами, ≤ и ≥ для записи неравенством. Корня нет — проверка числа
 * его не разбирает, верный ответ засчитался бы ошибкой. */
export const SYMBOLS: { show: string; insert: string; label: string }[] = [
  { show: "−∞", insert: "-∞", label: "минус бесконечность" },
  { show: "+∞", insert: "+∞", label: "плюс бесконечность" },
  { show: "∪", insert: " ∪ ", label: "объединение" },
  { show: ";", insert: "; ", label: "точка с запятой" },
  { show: "(", insert: "(", label: "круглая скобка открывается" },
  { show: ")", insert: ")", label: "круглая скобка закрывается" },
  { show: "[", insert: "[", label: "квадратная скобка открывается" },
  { show: "]", insert: "]", label: "квадратная скобка закрывается" },
  { show: "≤", insert: "≤", label: "меньше или равно" },
  { show: "≥", insert: "≥", label: "больше или равно" },
];

/** Вставка знака туда, где стоит курсор; фокус возвращается в поле ответа. */
export function insertAtCursor(value: string, start: number, end: number, token: string): { value: string; caret: number } {
  return { value: value.slice(0, start) + token + value.slice(end), caret: start + token.length };
}
