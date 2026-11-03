"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { track } from "@/lib/analytics";

/** Просмотр страницы — событие page_viewed на каждый переход (журнал действий, docs/security/user-action-log.md).
 * track() берёт только путь, без параметров адреса: в них бывают токены (сброс пароля, приглашения). Админку не пишем. */
export function PageViewTracker() {
  const pathname = usePathname();
  useEffect(() => {
    if (pathname && !pathname.startsWith("/admin")) track("page_viewed");
  }, [pathname]);
  return null;
}
