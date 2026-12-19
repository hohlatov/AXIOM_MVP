"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "./api";
import { setGame, type Game } from "./game";

/** Картинка аватара: хранится на сервере, поэтому одна и та же на всех устройствах. Видит её только сам ученик. */
const URL = "/api/v1/game/avatar";
let cached: { key: string; image: Promise<string> } | null = null;   // аватар на экране не один, а запрос — один

function load(key: string): Promise<string> {
  if (cached?.key === key) return cached.image;
  const image = apiFetch<{ image: string }>(URL).then((r) => r.image);
  const mine = { key, image };
  cached = mine;
  image.catch(() => { if (cached === mine) cached = null; });        // обрыв связи — в следующий раз спросим снова
  return image;
}

/** null — картинки нет или она ещё грузится. version меняется с каждой новой картинкой. */
export function useAvatar(userId: string | undefined, version: string | null | undefined): string | null {
  const key = userId && version ? `${userId}:${version}` : null;
  const [loaded, setLoaded] = useState<{ key: string; url: string } | null>(null);
  useEffect(() => {
    if (!key) return;
    let alive = true;
    load(key).then((url) => { if (alive) setLoaded({ key, url }); }).catch(() => { /* останутся инициалы */ });
    return () => { alive = false; };
  }, [key]);
  return loaded && loaded.key === key ? loaded.url : null;
}

export async function uploadAvatar(image: string): Promise<void> {
  setGame(await apiFetch<Game>(URL, { method: "PUT", body: JSON.stringify({ image }) }));
}
export async function deleteAvatar(): Promise<void> {
  setGame(await apiFetch<Game>(URL, { method: "DELETE" }));
}
