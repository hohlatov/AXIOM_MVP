"use client";

import { useEffect, useState } from "react";
import type { Tone } from "./look";

/**
 * Своё фото на обложку и обои. Оно остаётся в браузере ученика (IndexedDB) и на сервер не уходит. Аватар — на сервере
 * (lib/avatar.ts); kind "avatar" здесь — только прежняя картинка с этого устройства, её предлагаем перенести. Ключ — с id ученика: на общем
 * компьютере чужое фото не подставится. Храним data:-адрес: blob: запрещает наша CSP (next.config.js).
 */
export type PhotoKind = "avatar" | "cover" | "page";
export type Photo = { url: string; tone: Tone };

const STORE = "photos";
const EVENT = "axiom-photo";

function idb<T>(mode: IDBTransactionMode, action: (s: IDBObjectStore) => IDBRequest): Promise<T> {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("axiom-photos", 1);
    open.onupgradeneeded = () => open.result.createObjectStore(STORE);
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result, tx = db.transaction(STORE, mode), req = action(tx.objectStore(STORE));
      tx.oncomplete = () => { resolve(req.result as T); db.close(); };
      tx.onerror = tx.onabort = () => { reject(tx.error); db.close(); };
    };
  });
}

export async function savePhoto(userId: string, kind: PhotoKind, photo: Photo | null): Promise<void> {
  try {
    await idb("readwrite", (s) => (photo ? s.put(photo, `${userId}:${kind}`) : s.delete(`${userId}:${kind}`)));
  } catch {
    throw new Error("Браузер не дал сохранить фото: мало места или приватный режим.");
  }
  window.dispatchEvent(new Event(EVENT));
}

/** Аккаунт удалён — фото с этого устройства тоже. */
export async function clearPhotos(userId: string): Promise<void> {
  await Promise.allSettled((["avatar", "cover", "page"] as const).map((kind) => savePhoto(userId, kind, null)));
}

/** undefined — ещё читаем, null — фото на этом устройстве нет. */
export function usePhoto(userId: string | undefined, kind: PhotoKind, enabled = true): Photo | null | undefined {
  const [photo, setPhoto] = useState<Photo | null | undefined>(undefined);
  useEffect(() => {
    if (!userId || !enabled) return;
    let alive = true;
    const load = () => idb<Photo | undefined>("readonly", (s) => s.get(`${userId}:${kind}`))
      .then((p) => { if (alive) setPhoto(p ?? null); }).catch(() => { if (alive) setPhoto(null); });
    void load();
    window.addEventListener(EVENT, load);
    return () => { alive = false; window.removeEventListener(EVENT, load); };
  }, [userId, kind, enabled]);
  return photo;
}

/** Открыть файл и сразу уменьшить: снимок с телефона на 12–48 Мп иначе тормозит каждый кадр. */
export async function openPhoto(file: File, maxSide: number): Promise<HTMLCanvasElement> {
  if (!file.type.startsWith("image/")) throw new Error("Нужна картинка: JPG, PNG или WebP.");
  if (file.size > 20 * 1024 * 1024) throw new Error("Файл больше 20 МБ. Выбери фото поменьше.");
  const url = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(new Error("Не получилось прочитать файл."));
    reader.readAsDataURL(file);
  });
  const img = await new Promise<HTMLImageElement>((resolve, reject) => {
    const el = new Image();
    el.onload = () => resolve(el);
    el.onerror = () => reject(new Error("Не получилось открыть фото. Попробуй JPG или PNG."));
    el.src = url;
  });
  const scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
  return draw(img, 0, 0, img.naturalWidth, img.naturalHeight, Math.round(img.naturalWidth * scale), Math.round(img.naturalHeight * scale));
}

function draw(src: CanvasImageSource, sx: number, sy: number, sw: number, sh: number, w: number, h: number): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#fff";            // прозрачный PNG в JPEG иначе станет чёрным
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(src, sx, sy, sw, sh, 0, 0, w, h);
  return canvas;
}

export type Crop = { zoom: number; x: number; y: number };   // zoom ≥ 1; x, y от −1 до 1 — сдвиг кадра
export function cropSquare(src: HTMLCanvasElement, { zoom, x, y }: Crop, size: number): HTMLCanvasElement {
  const side = Math.min(src.width, src.height) / zoom;
  return draw(src, ((src.width - side) / 2) * (1 + x), ((src.height - side) / 2) * (1 + y), side, side, size, size);
}

/** Самое тёмное и самое светлое место фото — по нему подбирается подложка под текст (lib/look.ts). */
export function toPhoto(canvas: HTMLCanvasElement): Photo {
  const small = draw(canvas, 0, 0, canvas.width, canvas.height, 16, 16).getContext("2d")!.getImageData(0, 0, 16, 16).data;
  const tones: number[] = [];
  for (let i = 0; i < small.length; i += 4) tones.push(0.2126 * small[i] + 0.7152 * small[i + 1] + 0.0722 * small[i + 2]);
  return { url: canvas.toDataURL("image/jpeg", 0.82), tone: { min: Math.round(Math.min(...tones)), max: Math.round(Math.max(...tones)) } };
}
