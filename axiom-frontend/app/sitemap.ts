import type { MetadataRoute } from "next";
import { PUBLIC_PAGES, siteOrigin } from "@/lib/site";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const origin = await siteOrigin();
  return Object.keys(PUBLIC_PAGES).map((path) => ({ url: `${origin}${path}` }));
}
