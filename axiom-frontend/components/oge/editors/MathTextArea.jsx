"use client";
import React,{useRef} from "react";
import {formatMathTypingWithCaret} from "./math/typing";

const BASE_TOOLS=[["×","·"],["x²","²"],["x³","³"],["√","√("],["ⁿ√","³√("],["Дробь","/"],["=","="],["≠","≠"],["≤","≤"],["≥","≥"]];
const GEOMETRY_TOOLS=[["∠","∠"],["°","°"],["△","△"],["⟂","⟂"],["∥","∥"],["≅","≅"]];

export default function MathTextArea({value,onChange,placeholder,rows=7,geometry=false,className=""}){
  const ref=useRef(null);
  const update=event=>{
    const caret=event.target.selectionStart??event.target.value.length;
    const formatted=formatMathTypingWithCaret(event.target.value,caret);
    onChange?.(formatted.value);
    requestAnimationFrame(()=>{
      ref.current?.focus();
      ref.current?.setSelectionRange?.(formatted.caret,formatted.caret);
    });
  };
  const insert=token=>{
    const el=ref.current,start=el?.selectionStart??value.length,end=el?.selectionEnd??start;
    const next=String(value||"").slice(0,start)+token+String(value||"").slice(end);
    onChange?.(next);
    requestAnimationFrame(()=>{
      el?.focus();
      const pos=start+token.length;
      el?.setSelectionRange?.(pos,pos);
    });
  };
  return <div className={`mathTextArea ${className}`}>
    <div className="mathTextToolbar" aria-label="Полезные математические символы">
      {[...BASE_TOOLS,...(geometry?GEOMETRY_TOOLS:[])].map(([label,token])=><button type="button" key={label+token} onMouseDown={e=>e.preventDefault()} onClick={()=>insert(token)}>{label}</button>)}
    </div>
    <textarea ref={ref} rows={rows} value={value} onChange={update} placeholder={placeholder}/>
    <small className="mathTypingHint"><code>x^2</code> превращается в <b>x²</b>, а <code>*</code> — в знак умножения <b>·</b>.</small>
  </div>;
}
