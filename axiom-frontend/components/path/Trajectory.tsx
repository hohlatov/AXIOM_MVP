import Link from "next/link";

import { lessonHref, type PathData, PLACEMENT_LABELS, STEP_STATUS_LABELS, type StepStatus } from "@/lib/learning";

const STATUS_STYLES: Record<StepStatus, string> = {
  locked: "border-dashed border-hairline text-muted",
  available: "border-hairline text-ink",
  in_progress: "border-indigo text-sigtext",
  mastered: "border-indigo bg-indigo text-onprimary",
  review_due: "border-amber text-amber",
};

/** Семь тем ОГЭ по порядку; открыть можно любую, даже закрытую. advise — отметить совет «Пути»: рядом с «Уроком на
 * сегодня» его не показываем, иначе на главной два разных «начни отсюда». Классы trajectory* сами вид не меняют:
 * по ним новый дизайн Flow рисует линию пути (styles/trajectory.css). */
export function Trajectory({ path, advise }: { path: PathData; advise: boolean }) {
  return (
    <ol aria-label="Темы по порядку" className="trajectory space-y-2">
      {path.steps.map((s) => {
        const next = advise && s.topic === path.recommended_topic;
        return (
          <li key={s.topic} data-status={s.status}>
            <Link href={lessonHref(s.topic, s.status === "review_due" ? "review" : "lesson")} aria-current={next ? "step" : undefined}
                  className={`focus-ring flex items-center gap-3.5 rounded-xl border bg-card px-3.5 py-3 hover:bg-paper ${
                    next ? "border-indigo/50" : "border-hairline"}`}>
              <span aria-hidden="true"
                    className={`trajectoryMark flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 font-mono text-sm ${STATUS_STYLES[s.status]}`}>
                {s.status === "mastered" ? "✓" : s.order}
              </span>
              <span className="trajectoryText min-w-0 flex-1">
                <span className={`trajectoryTitle block text-base font-medium ${s.status === "locked" ? "text-muted" : "text-ink"}`}>{s.topic}</span>
                <span className="trajectoryMeta block text-sm text-muted">
                  <span className="trajectoryStatus">{STEP_STATUS_LABELS[s.status]}</span>
                  {s.placement && s.status === "available" && (
                    <><span className="trajectoryDot">{" · "}</span><span className="trajectoryCheck">{`по проверке: ${PLACEMENT_LABELS[s.placement]}`}</span></>
                  )}
                  <span className="trajectoryDot">{" · "}</span><span className="trajectoryTime">{`~${s.minutes} мин`}</span>
                </span>
              </span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}
