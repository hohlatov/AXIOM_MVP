export const CORE = [
  ["=","="],["≠","\\ne"],["<","<"],[">",">"],["≤","\\le"],["≥","\\ge"],
  ["⇒","\\Rightarrow"],["⇔","\\Leftrightarrow"],["±","\\pm"]
];

export const STRUCTURES = [
  ["Дробь","\\frac{#0}{#?}"],["√","\\sqrt{#0}"],["ⁿ√a","\\sqrt[#0]{#?}"],["√aⁿ","\\sqrt{#0^{#?}}"],["a²","^{2}"],
  ["aⁿ","^{#0}"],["|a|","\\left|#0\\right|"],
  ["( )","\\left(#0\\right)"],
  ["Система","\\begin{cases}#0\\\\#?\\end{cases}"]
];

export const SETS = [
  ["∈","\\in"],["∉","\\notin"],["∪","\\cup"],["∩","\\cap"],
  ["−∞","-\\infty"],["+∞","+\\infty"]
];

export const GEOMETRY = [
  ["∠","\\angle"],["°","^{\\circ}"],["△","\\triangle"],
  ["⟂","\\perp"],["∥","\\parallel"],["≅","\\cong"]
];
