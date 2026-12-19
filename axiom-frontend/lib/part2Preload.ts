/**
 * Предзагрузка редактора части 2 (гипотеза E2, docs/qa/e2-part2-editor.md).
 *
 * Модуль редакторов (mathlive и редакторы Валентины, ~250 КБ в сжатом виде) раньше грузился, только когда ученик
 * открывал №20, и тот ждал ~2,2 с на медленном 4G. Теперь — заранее, пока ученик решает 1–19: страница варианта
 * показывает невидимый Part2Preload (components/oge/editors/Part2Preload.tsx), а модуль у него общий с карточкой.
 * По модели (docs/product/theory-engineering.md) одного модуля мало: карточка №20 показывает редактор после запроса
 * сохранённого решения, поэтому заранее запрашиваются и решения заданий 20–25 варианта.
 *
 * Загрузка начинается после первого ответа, когда браузер простаивает (способ Б). Сравнение со способами «при открытии №20»
 * и «сразу при открытии варианта» — в docs/qa/e2-part2-editor.md.
 */
import { apiFetch } from "@/lib/api";
import type { OgeSubmission } from "@/lib/oge";

const submissions = new Map<string, Promise<OgeSubmission | null>>();
let startedFor = "";

/** Сохранённое решение, запрошенное заранее (берётся один раз), или undefined — тогда карточка запросит сама. */
export function takeSubmission(taskId: string): Promise<OgeSubmission | null> | undefined {
  const p = submissions.get(taskId);
  submissions.delete(taskId);
  return p;
}

function preload(part2TaskIds: string[], showPreload: () => void) {
  const key = part2TaskIds.join(",");
  if (!key || startedFor === key) return;
  startedFor = key;
  showPreload();
  for (const id of part2TaskIds) {
    const p = apiFetch<OgeSubmission | null>(`/api/v1/oge/tasks/${id}/submission`);
    p.catch(() => submissions.delete(id));                // не вышло — карточка запросит сама, как раньше
    submissions.set(id, p);
  }
}

function whenIdle(fn: () => void) {
  const w = window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number };
  if (w.requestIdleCallback) w.requestIdleCallback(fn, { timeout: 5000 });
  else setTimeout(fn, 1000);                               // Safari: requestIdleCallback нет
}

/** Ученик получил вердикт: грузим в ближайший простой, пока он читает итог и следующее условие. */
export function onAnswerShown(part2TaskIds: string[], showPreload: () => void) {
  if (startedFor !== part2TaskIds.join(",")) whenIdle(() => preload(part2TaskIds, showPreload));
}
