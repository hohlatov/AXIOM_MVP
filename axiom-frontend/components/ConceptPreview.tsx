"use client";

import { Manrope } from "next/font/google";
import { useEffect, useState } from "react";
import { CONCEPTS, type Concept, readConcept, setConcept } from "@/lib/concept";
import { setTheme } from "@/lib/theme";
import "@/styles/bridge.css";
import "@/styles/components.css";
import "@/styles/home.css";
import "@/styles/trajectory.css";
import "@/styles/practice.css";
import "@/styles/result.css";
import "@/styles/access.css";
import "@/styles/concepts/intelligence.css";
import "@/styles/concepts/universe.css";
import "@/styles/concepts/flow.css";

const manrope = Manrope({ subsets: ["latin", "cyrillic"], display: "swap" });

/** Переключатель концепций. Есть только в сборке с NEXT_PUBLIC_CONCEPT_PREVIEW=1, см. styles/README.md. */
export default function ConceptPreview() {
  const [current, setCurrent] = useState<Concept | null>(null);
  useEffect(() => setCurrent(readConcept()), []);
  const choose = (concept: Concept | null) => {
    setConcept(concept);
    setTheme("light"); // концепции сделаны для светлой темы, нынешний вид сравниваем в ней же
    setCurrent(concept);
  };
  return (
    <>
      <style>{`:root{--font-manrope:${manrope.style.fontFamily}}`}</style>
      <div role="group" aria-label="Дизайн-концепция" className="conceptSwitch">
        {[{ id: null, title: "Сейчас" }, ...CONCEPTS].map((c) => (
          <button key={c.title} type="button" aria-pressed={current === c.id} onClick={() => choose(c.id)}>{c.title}</button>
        ))}
      </div>
    </>
  );
}
