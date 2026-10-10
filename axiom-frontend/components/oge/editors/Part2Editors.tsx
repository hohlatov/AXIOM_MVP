"use client";

import { MathfieldElement } from "mathlive";
import GeometryEditor from "./GeometryEditor";
import GraphEditor from "./GraphEditor";
import MathSolutionEditor from "./MathSolutionEditor";
import TextSolutionEditor from "./TextSolutionEditor";
import "./editors.css";
import "./overrides.css";
import type { OgeTask, OgeWork } from "@/lib/oge";

// Шрифты формул — те же KaTeX_*, что уже подключены через katex.min.css (MathText); звуки клавиш не нужны.
// Так mathlive ничего не грузит со своего пути и укладывается в CSP font-src 'self'.
MathfieldElement.fontsDirectory = null;
MathfieldElement.soundsDirectory = null;

/**
 * Редакторы развёрнутого решения из сервиса Валентины, разложенные по номерам как у неё (SecondPartWorkspace):
 * 20–21 — пошаговая запись формул (mathlive), 22 — текст + график, 23–25 — чертёж + текст с обоснованием.
 * Импортируется только через next/dynamic без SSR: mathlive и редакторы обращаются к window.
 */
export default function Part2Editors({ task, work, onChange }: {
  task: OgeTask;
  work: OgeWork;
  onChange: (patch: Partial<OgeWork>) => void;
}) {
  const n = task.number;
  const solution = { steps: work.steps };
  const setSteps = (s: { steps: OgeWork["steps"] }) => onChange({ steps: s.steps });
  return (
    <div className="ve mt-5">
      {n <= 21 && (
        <section className="workspace single">
          <MathSolutionEditor taskNumber={n} taskLabel={`Задание ${n}`} value={solution} onChange={setSteps} />
        </section>
      )}
      {n === 22 && (
        <section className="workspace graphWorkspace">
          <TextSolutionEditor taskNumber={n} value={solution} onChange={setSteps} />
          <GraphEditor value={work.graph} taskMeta={{ task_number: n, subtopic: task.subtopic }} onChange={(graph: OgeWork["graph"]) => onChange({ graph })} />
        </section>
      )}
      {n >= 23 && (
        <section className="geometryTaskFlow">
          <GeometryEditor value={work.geometry} onChange={(geometry: OgeWork["geometry"]) => onChange({ geometry })} />
          <TextSolutionEditor taskNumber={n} value={solution} onChange={setSteps} />
        </section>
      )}
    </div>
  );
}
