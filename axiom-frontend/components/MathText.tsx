"use client";

import katex from "katex";
import "katex/dist/katex.min.css";
import { useMemo } from "react";
import { splitMath } from "@/lib/mathSplit";

function render(tex: string, display: boolean): string {
  // trust:false — запрещает \href, \includegraphics и т. п.; текст формулы приходит от модели.
  return katex.renderToString(tex, { throwOnError: false, displayMode: display, trust: false, strict: "ignore" });
}

/** Текст с формулами. Всё, что не формула, выводится как обычный текст (React экранирует его сам). */
export function MathText({ text, className = "" }: { text: string; className?: string }) {
  const parts = useMemo(() => splitMath(text), [text]);
  return (
    <span className={`whitespace-pre-wrap ${className}`}>
      {parts.map((p, i) =>
        p.math ? (
          <span key={i} dangerouslySetInnerHTML={{ __html: render(p.text, p.display) }} />
        ) : (
          <span key={i}>{p.text}</span>
        )
      )}
    </span>
  );
}
