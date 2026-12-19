"use client";

import { MathfieldElement } from "mathlive";
import { useEffect, useState } from "react";
import GeometryEditor from "./GeometryEditor";
import GraphEditor from "./GraphEditor";
import MathSolutionEditor from "./MathSolutionEditor";
import "./editors.css";
import "./overrides.css";
import type { SkillTask } from "@/lib/skills";

MathfieldElement.fontsDirectory = null;   // шрифты формул — уже подключённые KaTeX (CSP font-src 'self')
MathfieldElement.soundsDirectory = null;

type Work = { solution: { steps: { id: string; latex: string }[] }; graph: unknown; geometry: unknown };

/** Редактор графика отдаёт пустой график сразу при открытии, чертёжный — пустую модель: это ещё не решение. */
function isEmpty(w: Work): boolean {
  const g = w.graph as { points?: unknown[]; curves?: unknown[] } | null;
  const geo = w.geometry as { model?: { points?: Record<string, unknown> } } | null;
  return !w.solution.steps.some((s) => s.latex.trim()) && !(g?.points?.length || g?.curves?.length)
    && !Object.keys(geo?.model?.points ?? {}).length;
}

/**
 * Рабочая область задания навыка с развёрнутым решением — как SkillSecondPartEditor Валентины: решение формулами,
 * плюс график или чертёж. Наружу отдаёт работу целиком строкой JSON — в таком виде её проверяет модель.
 * Импортируется только через next/dynamic без SSR.
 */
export default function SkillEditors({ task, onChange }: { task: Pick<SkillTask, "id" | "skill" | "topic" | "workspace_type" | "oge_number" | "graph_spec">; onChange: (json: string) => void }) {
  const [work, setWork] = useState<Work>({ solution: { steps: [{ id: "step_1", latex: "" }] }, graph: null, geometry: null });
  const mode = task.workspace_type;
  const n = task.oge_number ?? (mode === "graph" ? 22 : mode === "geometry" ? 25 : 21);
  const label = task.oge_number ? `Задание ${task.oge_number}` : "Мост к ЕГЭ";
  const patch = (part: Partial<Work>) => setWork((w) => ({ ...w, ...part }));
  useEffect(() => { onChange(isEmpty(work) ? "" : JSON.stringify(work)); }, [work]);
  const solution = <MathSolutionEditor taskNumber={n} taskLabel={label} value={work.solution} onChange={(s: Work["solution"]) => patch({ solution: s })} />;
  return (
    <div className="ve mt-5">
      {mode === "solution" && <section className="workspace single">{solution}</section>}
      {mode === "graph" && (
        <section className="workspace graphWorkspace">
          {solution}
          <GraphEditor value={null} taskMeta={{ task_number: n, subtopic: task.skill }} onChange={(graph: unknown) => patch({ graph })} />
        </section>
      )}
      {mode === "geometry" && (
        <section className="geometryTaskFlow">
          <GeometryEditor value={null} onChange={(geometry: unknown) => patch({ geometry })} />
          {solution}
        </section>
      )}
    </div>
  );
}
