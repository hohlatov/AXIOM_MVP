import type { Metadata } from "next";
import { headers } from "next/headers";

/** Адрес сайта из запроса: для абсолютных ссылок в карточках, карте сайта и canonical. Домен в код не зашиваем. */
export async function siteOrigin(): Promise<string> {
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "goaxiom.ru";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  return `${proto}://${host}`;
}

/** Страницы, которым место в поиске. Все остальные закрыты в app/layout.tsx. */
export const PUBLIC_PAGES = {
  "/": {
    title: "Подготовка к ОГЭ по математике: прогноз и план занятий · AXIOM",
    description: "Узнай за 10 минут и без регистрации свой ориентир по баллам за первую часть ОГЭ по математике. Потом занятия по 20 минут, разбор ошибок и повторение.",
  },
  "/quiz": {
    title: "Прогноз ОГЭ по математике за 10 минут · AXIOM",
    description: "12 заданий первой части ОГЭ по математике без регистрации. В конце увидишь ориентир по баллам, сильные и слабые номера.",
  },
  "/help": {
    title: "Помощь ученикам, родителям и учителям · AXIOM",
    description: "Ответы на частые вопросы: с чего начать, как родителю получать отчёт и как подключиться к классу.",
  },
} as const;

/**
 * Описание открытой страницы. `robots: null` снимает запрет из общего layout. Слово index сюда не пишем: пока поиск
 * закрыт заголовком в Caddyfile, Яндекс из двух противоречивых указаний выбрал бы разрешающее.
 */
export async function publicMetadata(path: keyof typeof PUBLIC_PAGES): Promise<Metadata> {
  const { title, description } = PUBLIC_PAGES[path];
  const url = `${await siteOrigin()}${path}`;
  return {
    title,
    description,
    robots: null,
    alternates: { canonical: url },
    openGraph: { title, description, url, type: "website", siteName: "AXIOM", locale: "ru_RU" },
  };
}
