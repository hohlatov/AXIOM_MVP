"use client";
import React, {useEffect, useRef, useState} from "react";
import "mathlive";
import {CORE,STRUCTURES,SETS,GEOMETRY} from "./math/palettes";

function MathLine({value,onChange,onEnter,register}){
  const ref=useRef(null);

  useEffect(()=>{
    const el=ref.current;
    if(!el) return;
    el.smartMode=true;
    el.smartFence=true;
    el.smartSuperscript=true;
    el.value=value || "";
    const input=()=>onChange(el.value);
    const key=(e)=>{
      if(e.key==="*"){
        e.preventDefault();
        el.executeCommand(["insert","\\cdot"]);
        onChange(el.value);
        return;
      }
      if(e.key==="Enter"){
        e.preventDefault();
        onEnter();
      }
    };
    el.addEventListener("input",input);
    el.addEventListener("keydown",key);
    register(el);
    return ()=>{
      el.removeEventListener("input",input);
      el.removeEventListener("keydown",key);
    };
  },[]);

  return <math-field ref={ref} virtual-keyboard-mode="manual" default-mode="math" smart-mode smart-fence smart-superscript></math-field>;
}

export default function MathSolutionEditor({taskNumber,taskLabel,value,onChange}){
  const [steps,setSteps]=useState(value?.steps?.map(x=>x.latex) || [""]);
  const [active,setActive]=useState(0);
  const refs=useRef({});
  const geometry=taskNumber>=23;

  useEffect(()=>{
    const next=value?.steps?.map(x=>x.latex) || [""];
    setSteps(next.length ? next : [""]);
    setActive(0);
  },[taskNumber]);

  const emit=(next)=>{
    setSteps(next);
    onChange?.({
      steps: next.map((latex,i)=>({
        id:`step_${i+1}`,
        latex
      }))
    });
  };

  const change=(i,v)=>{
    const next=steps.map((x,j)=>j===i?v:x);
    emit(next);
  };

  const addAfter=(i)=>{
    const next=[...steps];
    next.splice(i+1,0,"");
    emit(next);
    setActive(i+1);
    setTimeout(()=>refs.current[i+1]?.focus(),0);
  };

  const insert=(latex)=>{
    const el=refs.current[active];
    if(!el) return;
    el.executeCommand(["insert",latex]);
    el.focus();
    change(active,el.value);
  };

  const palette=[...CORE,...STRUCTURES,...SETS,...(geometry?GEOMETRY:[])];

  return (
    <section className="mathEditor">
      <div className="sectionHeader">
        <div>
          <small>{taskLabel||`Задание ${taskNumber}`}</small>
          <h1>{taskNumber>=23 ? "Решение / доказательство" : "Решение"}</h1>
        </div>
        <span className="modeBadge">
          {taskNumber>=23 ? "геометрия" : taskNumber===22 ? "график" : "алгебра"}
        </span>
      </div>

      <div className="toolbar">
        {palette.map(([label,latex])=>(
          <button
            key={label+latex}
            onMouseDown={e=>e.preventDefault()}
            onClick={()=>insert(latex)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="steps">
        {steps.map((v,i)=>(
          <div className="step" key={i}>
            <span>{i+1}</span>
            <MathLine
              value={v}
              onChange={x=>change(i,x)}
              onEnter={()=>addAfter(i)}
              register={el=>refs.current[i]=el}
            />
          </div>
        ))}
        <button className="addStep" onClick={()=>addAfter(steps.length-1)}>
          ＋ Новый шаг
        </button>
      </div>
    </section>
  );
}
