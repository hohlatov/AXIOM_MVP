/** Нужны ли кнопки промежутков (∞, ∪, скобки): №13 ОГЭ и любые задания про неравенства и промежутки. */
export function needsIntervalKeys(question: string, ogeNumber?: number | null): boolean {
  return ogeNumber === 13 || /неравенств|промежут/i.test(question);
}
