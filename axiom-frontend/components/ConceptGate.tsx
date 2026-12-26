"use client";

import dynamic from "next/dynamic";

/** Сравнение дизайн-концепций на локальном стенде (styles/README.md). Условие стоит здесь, а не в серверном layout.tsx:
 * только из клиентского файла сборка без флага выбрасывает и переключатель, и его стили. */
const ConceptPreview = process.env.NEXT_PUBLIC_CONCEPT_PREVIEW === "1" ? dynamic(() => import("./ConceptPreview")) : null;

export const ConceptGate = () => (ConceptPreview ? <ConceptPreview /> : null);
