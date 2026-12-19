import { MathText } from "@/components/MathText";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import type { PracticeLesson } from "@/lib/practice";
import type { Worked } from "@/lib/topicLessons";

type Column = { top: string; operator: string; bottom: string; result: string };

/** Правило по шагам с примером (её FractionLesson): в уроке и в подсказке к заданию. */
export function LessonRule({ lesson }: { lesson: PracticeLesson }) {
  return (
    <section className="fractionLesson" aria-label={lesson.title || "Правило"}>
      {lesson.title && <h3><MathText text={lesson.title} /></h3>}
      {lesson.intro && <p className="fractionLessonIntro"><MathText text={lesson.intro} /></p>}
      <p className="fractionLessonLead">Действуй по шагам:</p>
      <ol>
        {lesson.steps.map((s, i) => (
          <li key={i}>
            <strong><MathText text={s.action} /></strong>{s.detail && <> <MathText text={s.detail} /></>}
            {!!s.items?.length && <ul>{s.items.map((x, j) => <li key={j}><MathText text={x} /></li>)}</ul>}
          </li>
        ))}
      </ol>
      {lesson.formula && <div className="fractionLessonFormula"><strong>Формула:</strong> <MathText text={lesson.formula} /></div>}
      {lesson.example.length > 0 && (
        <div className="fractionLessonExample">
          {lesson.example_label && <h4>{lesson.example_label}</h4>}
          {lesson.example_graph_spec && <PracticeVisual spec={lesson.example_graph_spec} />}
          {lesson.example.map((x, i) => (typeof x === "string" ? <p key={i}><MathText text={x} /></p> : <ColumnSum key={i} sum={x} />))}
        </div>
      )}
      {lesson.rule && <p className="fractionLessonRule"><strong>Главное правило:</strong> <MathText text={lesson.rule} /></p>}
      {lesson.important && <p className="fractionLessonImportant"><strong>Важно:</strong> <MathText text={lesson.important} /></p>}
    </section>
  );
}

/** Вычисление столбиком. */
function ColumnSum({ sum }: { sum: Column }) {
  return (
    <div className="fractionColumn" role="math" aria-label={`${sum.top} ${sum.operator} ${sum.bottom} = ${sum.result}`}>
      <div><span /><span>{sum.top}</span></div>
      <div><span>{sum.operator === "-" ? "−" : sum.operator}</span><span>{sum.bottom}</span></div>
      <div className="fractionColumnResult"><span /><span>{sum.result}</span></div>
    </div>
  );
}

/** Условие с рисунком — у разобранных заданий. */
export function WorkedCondition({ task }: { task: Worked }) {
  return (
    <>
      <p><MathText text={task.statement} /></p>
      {task.graph_spec && <PracticeVisual spec={task.graph_spec} />}
      {task.diagram && <PracticeVisual spec={task.diagram} />}
      {task.options.length > 0 && <ol>{task.options.map((o, i) => <li key={i}><MathText text={o} /></li>)}</ol>}
    </>
  );
}

/** Разбор задачи посложнее: условие, решение по шагам, ответ. */
export function WorkedExample({ task }: { task: Worked }) {
  return (
    <section className="fractionLesson">
      <h3>Разбор примера</h3>
      <WorkedCondition task={task} />
      <ol>{task.steps.map((s, i) => <li key={i}><MathText text={s} /></li>)}</ol>
      {task.answer && <p>Ответ: <MathText text={task.answer} /></p>}
    </section>
  );
}
