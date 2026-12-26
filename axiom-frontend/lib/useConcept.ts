import { useEffect, useState } from "react";
import { type Concept, readConcept } from "./concept";

const PREVIEW = process.env.NEXT_PUBLIC_CONCEPT_PREVIEW === "1";

/** Выбранная концепция; без флага предпросмотра всегда null. Нужна там, где мало стилей: открыть траекторию, сменить блок. */
export function useConcept(): Concept | null {
  const [concept, setCurrent] = useState<Concept | null>(null);
  useEffect(() => {
    if (PREVIEW) {
      const read = () => setCurrent(readConcept());
      read();
      const observer = new MutationObserver(read);
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-concept"] });
      return () => observer.disconnect();
    }
  }, []);
  return concept;
}
