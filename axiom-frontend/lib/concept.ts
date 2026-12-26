// Без "use client": app/layout.tsx (серверный) вставляет CONCEPT_INIT в <head>, как и lib/themeInit.ts.

/** Дизайн-концепции для сравнения на локальном стенде. Без NEXT_PUBLIC_CONCEPT_PREVIEW=1 в сборке нет ни стилей, ни переключателя. */
export const CONCEPTS = [
  { id: "intelligence", title: "Intelligence" },
  { id: "universe", title: "Universe" },
  { id: "flow", title: "Flow" },
] as const;
export type Concept = (typeof CONCEPTS)[number]["id"];

const KEY = "axiom-concept"; // sessionStorage: у каждой вкладки своя концепция, их можно открыть рядом

export const isConcept = (value: unknown): value is Concept => CONCEPTS.some((c) => c.id === value);

/** Ставит концепцию до отрисовки, чтобы не мелькал нынешний вид. Тема светлая, даже если в другой вкладке включили тёмную. */
export const CONCEPT_INIT = `(function(){try{var c=sessionStorage.getItem('${KEY}');
if(${JSON.stringify(CONCEPTS.map((c) => c.id))}.indexOf(c)>=0){var d=document.documentElement.dataset;d.concept=c;d.theme=d.themePref='light'}}catch(e){}})()`;

export const readConcept = (): Concept | null => {
  const value = document.documentElement.dataset.concept;
  return isConcept(value) ? value : null;
};

/** null – нынешний вид. */
export function setConcept(concept: Concept | null): void {
  if (concept) document.documentElement.dataset.concept = concept;
  else delete document.documentElement.dataset.concept;
  try {
    if (concept) sessionStorage.setItem(KEY, concept);
    else sessionStorage.removeItem(KEY);
  } catch { /* приватный режим: выбор действует до перезагрузки */ }
}
