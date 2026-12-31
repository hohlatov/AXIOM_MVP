import type { MetadataRoute } from "next";
import { siteOrigin } from "@/lib/site";

/** Страницы здесь не запрещаем: иначе робот не увидит на них noindex. Открыт ли сайт для поиска, решает Caddyfile. */
export default async function robots(): Promise<MetadataRoute.Robots> {
  return { rules: { userAgent: "*", allow: "/", disallow: "/api/" }, sitemap: `${await siteOrigin()}/sitemap.xml` };
}
