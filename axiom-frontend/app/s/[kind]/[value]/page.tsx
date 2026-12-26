import type { Metadata } from "next";
import { headers } from "next/headers";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Logo } from "@/components/Logo";
import { parseShare } from "@/lib/share";

type Props = { params: Promise<{ kind: string; value: string }>; searchParams: Promise<{ r?: string }> };

/** Адрес сайта для og:image: ВКонтакте и мессенджеры берут картинку только по абсолютной ссылке. */
async function origin(): Promise<string> {
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "goaxiom.ru";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  return `${proto}://${host}`;
}

const refCode = (r?: string) => (r ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { kind, value } = await params;
  const card = parseShare(kind, value);
  if (!card) return {};
  const image = `${await origin()}/s/${kind}/${value}/card.png`;
  const title = `${card.headline} · AXIOM`;
  return {
    title,
    description: card.sub,
    openGraph: { title, description: card.sub, type: "website", siteName: "AXIOM",
                 images: [{ url: image, width: 1200, height: 630, alt: card.alt }] },
    twitter: { card: "summary_large_image", title, description: card.sub, images: [image] },
  };
}

/**
 * Карточка, которой ученик поделился (growth-features R6 + A6). Открыта без входа; ведёт на «прогноз за 10 минут».
 * Если в ссылке код приглашения (?r=) — он запоминается, как на /r/<код>, и после регистрации засчитается другу.
 */
export default async function SharePage({ params, searchParams }: Props) {
  const { kind, value } = await params;
  const card = parseShare(kind, value);
  if (!card) notFound();
  const r = refCode((await searchParams).r);
  return (
    <div className="min-h-screen bg-dot-grid px-4 py-10">
      <main className="mx-auto max-w-2xl">
        <Link href="/" className="inline-block focus-ring rounded-md"><Logo className="text-xl" /></Link>
        <article className="mt-6 rounded-card border border-hairline bg-card p-5 sm:p-8">
          <p className="font-mono text-xs text-muted">{card.kicker}</p>
          <h1 className="mt-2 font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">{card.headline}</h1>
          <p className="mt-2 text-sm text-muted">{card.sub}</p>
          {/* eslint-disable-next-line @next/next/no-img-element -- картинка с нашего же сервера, оптимизатор не нужен */}
          <img src={`/s/${kind}/${value}/card.png`} alt={card.alt} width={1200} height={630}
               className="mt-5 h-auto w-full rounded-lg border border-hairline" />
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <Link href={r ? `/r/${r}?to=quiz` : "/quiz"}
                  className="ui-button ui-button-primary focus-ring grid min-h-12 place-items-center rounded-lg bg-indigo px-6 text-sm font-semibold text-onprimary hover:bg-indigo-hover">
              Узнать свой прогноз ОГЭ за 10 минут
            </Link>
            <Link href={r ? `/r/${r}` : "/register"}
                  className="ui-button ui-button-secondary focus-ring grid min-h-12 place-items-center rounded-lg border border-hairline bg-card px-6 text-sm font-semibold text-ink hover:bg-raised">
              Начать бесплатно
            </Link>
          </div>
          <p className="mt-4 text-xs text-muted">
            AXIOM: бесплатная подготовка к ОГЭ по математике. План на неделю, разбор ошибок, прогноз баллов.
          </p>
        </article>
      </main>
    </div>
  );
}
