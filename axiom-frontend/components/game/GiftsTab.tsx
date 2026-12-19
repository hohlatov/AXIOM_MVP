"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { coinsText, patchProfile, refreshGame, type Catalogue, type Game, type GiftItem, type ReceivedGift, type SentGift } from "@/lib/game";
import type { Act } from "./parts";

type Gifts = { received: ReceivedGift[]; sent: SentGift[] };

// crypto.randomUUID нет на http-страницах и в старых браузерах
const uuid = () => "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
  (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16));

export function GiftsTab({ game, catalogue, act, busy, onTry }: {
  game: Game; catalogue: Catalogue; act: Act; busy: boolean; onTry: (id: string) => void;
}) {
  const [gifts, setGifts] = useState<Gifts | null>(null);
  const [kind, setKind] = useState<"sticker" | "prank">("sticker");
  const [picked, setPicked] = useState<{ item: GiftItem; request: string } | null>(null);
  const [bought, setBought] = useState<SentGift | null>(null);
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const load = useCallback(() => apiFetch<Gifts>("/api/v1/game/gifts").then(setGifts), []);
  useEffect(() => { load().catch(() => setGifts({ received: [], sent: [] })); }, [load]);
  useEffect(() => { if (picked) dialog.current?.showModal(); else dialog.current?.close(); }, [picked]);

  const stickers = gifts?.received.filter((g) => g.item.kind === "sticker") ?? [];
  const pranks = gifts?.received.filter((g) => g.item.kind === "prank") ?? [];
  const pinned = game.stickers.map((g) => g.id);
  const close = () => { setPicked(null); setBought(null); };

  async function buy() {
    if (!picked) return;
    const ok = await act(async () => {
      const body = JSON.stringify({ item_id: picked.item.id, request_id: picked.request });
      setBought(await apiFetch<SentGift>("/api/v1/game/gifts", { method: "POST", body }));
      track("gift_sent", { item: picked.item.id });
      await Promise.all([load().catch(() => {}), refreshGame()]);
    });
    if (!ok) close();          // ошибка показана над вкладкой, под окном её не видно
  }
  async function redeem(e: FormEvent) {
    e.preventDefault();
    setNote("");
    await act(async () => {
      const g = await apiFetch<ReceivedGift>("/api/v1/game/gifts/redeem", { method: "POST", body: JSON.stringify({ code }) });
      track("gift_received", { item: g.item.id });
      setCode("");
      setNote(g.item.kind === "sticker" ? `Получен стикер «${g.item.title}» от ${g.from}!` : `Пакость от ${g.from} активирована на час. Снять её можно бесплатно на своей странице.`);
      await Promise.all([load().catch(() => {}), refreshGame()]);
    });
  }

  return (
    <div className="socialGifts">
      <section className="profileCard">
        <h2>Подарки и пакости</h2>
        <p className="rulesNote">Стикеры остаются в коллекции. Пакости захватывают обложку профиля на час. Купи подарок, передай код другу — он примет его в этом разделе.</p>
        <b>На счету: {coinsText(game.coins)}</b>
      </section>
      {note && <p className="giftNotice" role="status">{note}</p>}
      <section className="profileCard">
        <h3>Получить подарок</h3>
        <form className="redeemRow" onSubmit={redeem}>
          <input type="text" aria-label="Код подарка" placeholder="Код от друга" value={code} onChange={(e) => setCode(e.target.value)} maxLength={20} autoComplete="off" autoCapitalize="characters" />
          <button type="submit" className="primary" disabled={busy || code.trim().length < 8}>Открыть</button>
        </form>
        <label className="prankConsent">
          <input type="checkbox" className="h-5 w-5" checked={game.profile.allow_pranks} disabled={busy}
                 onChange={(e) => { const allow = e.target.checked; void act(() => patchProfile({ allow_pranks: allow })); }} />
          Разрешаю пакости на моём профиле
        </label>
        <small className="formHint">Без разрешения пакость не применяется. Отключение сразу снимает активный эффект. От одного друга — не больше одной пакости в день.</small>
      </section>

      <section className="profileCard">
        <div className="segmented" role="group" aria-label="Магазин подарков">
          {(["sticker", "prank"] as const).map((k) => (
            <button key={k} type="button" aria-pressed={k === kind} className={k === kind ? "active" : ""} onClick={() => setKind(k)}>{k === "sticker" ? "Стикеры" : "Пакости"}</button>
          ))}
        </div>
        <div className="giftGrid">
          {catalogue.gifts.filter((g) => g.kind === kind).map((g) => (
            <article key={g.id} className={`giftItem ${g.kind}`}>
              <span className="giftArt" aria-hidden="true">{g.emoji}</span>
              <h3>{g.title}</h3>
              <p>{g.caption}</p>
              {g.kind === "prank" && <small>Только профиль · 60 минут</small>}
              <button type="button" disabled={busy || game.coins < g.price} aria-label={`Подарить «${g.title}» за ${coinsText(g.price)}`}
                      onClick={() => { setBought(null); setPicked({ item: g, request: uuid() }); }}>Подарить · {g.price}</button>
              {g.kind === "prank" && g.id !== "prank.mystery" && <button type="button" style={{ marginTop: 0 }} onClick={() => onTry(g.id)}>Примерить на себе</button>}
            </article>
          ))}
        </div>
      </section>

      <section className="profileCard">
        <h3>Моя коллекция стикеров</h3>
        <p className="rulesNote">Выбери до трёх подарков для витрины на своей странице.</p>
        {stickers.length ? (
          <div className="giftGrid">
            {stickers.map((g) => {
              const on = pinned.includes(g.id);
              return (
                <article key={g.id} className="giftItem">
                  <span className="giftArt" aria-hidden="true">{g.item.emoji}</span><b>{g.item.title}</b><small>От {g.from}</small>
                  <button type="button" disabled={busy} aria-pressed={on} onClick={() => void act(() => patchProfile({ stickers: on ? pinned.filter((x) => x !== g.id) : [...pinned, g.id].slice(-3) }))}>
                    {on ? "Убрать с витрины" : "На витрину"}
                  </button>
                </article>
              );
            })}
          </div>
        ) : <p>Здесь появятся стикеры от друзей.</p>}
      </section>

      <section className="profileCard">
        <h3>Коды подарков</h3>
        <p className="rulesNote">Код получает тот, кому ты его передашь. Каждый код можно использовать один раз.</p>
        {gifts?.sent.map((g) => (
          <div key={g.id} className="giftHistory"><span>{g.item.emoji} {g.item.title}</span>{g.claimed ? <small>Получен другом</small> : <CopyCode code={g.code} />}</div>
        ))}
        {!gifts?.sent.length && <p>Пока нет отправленных подарков.</p>}
      </section>

      {pranks.length > 0 && (
        <section className="profileCard">
          <h3>История пакостей</h3>
          {pranks.map((g) => (
            <div key={g.id} className="giftHistory">
              <span>{g.item.emoji} {g.item.title} · от {g.from}</span><small>{g.active ? "Действует" : "Завершена"}</small>
              <button type="button" onClick={() => { setKind("prank"); setNote("Выбери ответную пакость и передай другу её код."); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Ответить пакостью</button>
            </div>
          ))}
        </section>
      )}

      <dialog ref={dialog} onClose={close} aria-label="Подарок другу" className="g-dialog w-[min(92vw,420px)] rounded-[20px] border border-hairline bg-card p-6 text-center text-ink">
        {picked && (
          <>
            <span className="giftArt" aria-hidden="true">{picked.item.emoji}</span>
            <h3>{picked.item.title}</h3>
            {bought ? (
              <><p className="rulesNote">Передай другу этот код. Он вводится в «Профиль» → «Подарки».</p><div className="my-4 flex flex-wrap items-center justify-center gap-3 text-lg"><CopyCode code={bought.code} /></div>
                <button type="button" className="primary w-full" onClick={close}>Готово</button></>
            ) : (
              <><p className="rulesNote">{picked.item.caption}. Спишется {coinsText(picked.item.price)}, ты получишь одноразовый код для друга.
                {picked.item.kind === "prank" ? " Пакость сработает, только если друг разрешил их в своём профиле." : ""}</p>
                <div className="mt-4 grid grid-cols-2 gap-2"><button type="button" onClick={close}>Отмена</button><button type="button" className="primary" disabled={busy} onClick={() => void buy()}>Купить за {picked.item.price}</button></div></>
            )}
          </>
        )}
      </dialog>
    </div>
  );
}

function CopyCode({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  function copy() {
    navigator.clipboard?.writeText(code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000); }).catch(() => {});
  }
  return <><code>{code}</code><button type="button" onClick={copy}>{copied ? "Скопирован" : "Скопировать"}</button></>;
}
