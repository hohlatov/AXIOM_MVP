"use client";
import React from "react";
import MathTextArea from "./MathTextArea";

export default function TextSolutionEditor({taskNumber,value,onChange}){
  const text=value?.steps?.[0]?.latex||"";
  const update=(next)=>onChange?.({steps:[{id:"step_1",latex:next}]});
  return <section className="textSolutionEditor">
    <div className="sectionHeader"><div><small>Задание {taskNumber}</small><h1>{taskNumber>=23?"Решение и обоснование":"Решение"}</h1></div><span className="modeBadge">текст и формулы</span></div>
    <p className="textSolutionHint">Запишите ход решения и обоснование в одном поле. Панель помогает вводить формулы и геометрические обозначения.</p>
    <MathTextArea rows={10} value={text} onChange={update} geometry={taskNumber>=23} placeholder="Запишите вычисления, пояснения и ответ…" />
  </section>;
}
