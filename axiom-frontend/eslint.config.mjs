import nextCoreWebVitals from "eslint-config-next/core-web-vitals";

// `next lint` был убран в Next.js 16 — линтим напрямую через eslint (см.
// package.json, скрипт "lint"). eslint-config-next для ESLint 9 уже
// экспортирует нативный flat config (массив объектов), не старый eslintrc-
// формат — FlatCompat здесь не нужен, простое расширение массива.
const eslintConfig = [
  ...nextCoreWebVitals,
  {
    ignores: [".next/**", "node_modules/**"],
  },
  {
    // eslint-plugin-react-hooks v6 (пришёл вместе с этим апгрейдом) добавил
    // строгие правила готовности к React Compiler — этот проект компилятор
    // не использует и не планирует. Обе выключенные ниже правила либо дают
    // ложные срабатывания на асинхронных обработчиках кликов, объявленных
    // в теле компонента (react-hooks/purity — Date.now()/track() внутри
    // event-handler'а, не во время рендера), либо требуют переписать
    // сквозной, единообразный по всему приложению паттерн
    // "useEffect(() => { loadX() }, [deps])" (react-hooks/set-state-in-effect) —
    // это отдельный, самостоятельный рефакторинг, не в объёме апгрейда
    // Next.js ради закрытия CVE. react-hooks/refs оставлено включённым и
    // реальные нарушения исправлены — это ловит настоящий баг (мутация рефа
    // во время рендера), а не архитектурное несогласие с существующим кодом.
    rules: {
      "react-hooks/purity": "off",
      "react-hooks/set-state-in-effect": "off",
    },
  },
  {
    // Редакторы развёрнутого решения перенесены из сервиса Валентины без правок (кроме путей импорта и
    // "use client"), чтобы её обновления переносились диффом. react-hooks/refs ругается на чтение истории
    // undo/redo в рендере для disabled у кнопок — перерисовку там даёт отдельный счётчик historyTick.
    files: ["components/oge/editors/**"],
    rules: {
      "react-hooks/refs": "off",
      "react-hooks/exhaustive-deps": "off",
    },
  },
];

export default eslintConfig;
