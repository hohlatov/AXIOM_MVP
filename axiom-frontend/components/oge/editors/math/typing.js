const SUPERSCRIPT = {
  "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
  "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
  "+": "⁺", "-": "⁻"
};

const toSuperscript = value => [...value].map(char => SUPERSCRIPT[char] || char).join("");

export function formatMathTyping(value = "") {
  return String(value)
    .replace(/\*/g, "·")
    .replace(/\^\(?([+-]?\d+)\)?/g, (_, exponent) => toSuperscript(exponent));
}

export function formatMathTypingWithCaret(value, caret) {
  return {
    value: formatMathTyping(value),
    caret: formatMathTyping(String(value).slice(0, caret)).length
  };
}
