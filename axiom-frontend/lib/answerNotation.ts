import { track } from "@/lib/analytics";
import { isAmbiguousAnswer } from "@/lib/api";

/**
 * Сервер не оценил ответ: запись можно прочитать по-разному («-6 0» — это −6 и 0 или −60?). Гипотеза E1,
 * docs/qa/answer-notation.md. Возвращает текст для ученика (как запись можно понять и как её написать) или null,
 * если ошибка другая. Каждый показ — событие answer_clarification_shown: из него считается доля уточнений (порог ≤ 5 %).
 */
export function clarification(e: unknown, source: string): string | null {
  if (!isAmbiguousAnswer(e)) return null;
  track("answer_clarification_shown", { source });
  return e.message;
}
