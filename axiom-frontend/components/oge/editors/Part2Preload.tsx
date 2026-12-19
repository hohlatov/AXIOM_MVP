"use client";

import Part2Editors from "./Part2Editors";

/**
 * Предзагрузка редакторов части 2 (гипотеза E2): ничего не рисует, а подключает модуль Part2Editors (mathlive и
 * редакторы). Страница варианта показывает этот компонент через next/dynamic без SSR, когда пора грузить заранее
 * (lib/part2Preload.ts). Модуль у сборщика общий с карточкой №20, поэтому при её открытии он уже скачан и выполнен.
 */
export default function Part2Preload() {
  void Part2Editors;
  return null;
}
