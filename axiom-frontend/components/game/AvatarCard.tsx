"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { patchProfile, type Game } from "@/lib/game";
import { cropSquare, openPhoto, savePhoto, toPhoto, usePhoto, type Crop } from "@/lib/photos";
import { Icon, UserAvatar, type Act } from "./parts";

export function FileButton({ label, onFile, disabled, primary = false }: { label: string; onFile: (f: File) => void; disabled?: boolean; primary?: boolean }) {
  return (
    <label className={`fileButton${primary ? " primary" : ""}${disabled ? " busy" : ""}`}>
      <Icon name="arrow" size={15} />{label}
      <input type="file" accept="image/*" disabled={disabled} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
    </label>
  );
}

export function AvatarCard({ game, act, busy }: { game: Game; act: Act; busy: boolean }) {
  const { user } = useAuth();
  const photo = usePhoto(user?.id, "avatar");
  const [source, setSource] = useState<HTMLCanvasElement | null>(null);
  const [crop, setCrop] = useState<Crop>({ zoom: 1, x: 0, y: 0 });
  const [preview, setPreview] = useState("");
  useEffect(() => { setPreview(source ? cropSquare(source, crop, 200).toDataURL("image/jpeg", 0.8) : ""); }, [source, crop]);
  const usesPhoto = game.profile.avatar === "photo" && !!photo;
  const slider = (label: string, key: keyof Crop, min: number, max: number, step: number) => (
    <label>{label}<input type="range" min={min} max={max} step={step} value={crop[key]} onChange={(e) => { const v = Number(e.target.value); setCrop((c) => ({ ...c, [key]: v })); }} /></label>
  );
  return (
    <section className="lookSection" aria-label="Аватар">
      <h3>Аватар</h3>
      <div className="avatarChoice">
        <UserAvatar size={64} />
        <div className="segmented" role="group" aria-label="Вид аватара">
          <button type="button" disabled={busy || !photo} aria-pressed={usesPhoto} className={usesPhoto ? "active" : ""} onClick={() => void act(() => patchProfile({ avatar: "photo" }))}>Фото</button>
          <button type="button" disabled={busy} aria-pressed={!usesPhoto} className={usesPhoto ? "" : "active"} onClick={() => void act(() => patchProfile({ avatar: "initials" }))}>Инициалы</button>
        </div>
        <FileButton label={photo ? "Заменить фото" : "Загрузить фото"} disabled={busy}
                    onFile={(f) => void act(async () => { setSource(await openPhoto(f, 1024)); setCrop({ zoom: 1, x: 0, y: 0 }); })} />
        {photo && <button type="button" className="ghostDanger" disabled={busy}
                          onClick={() => void act(async () => { await patchProfile({ avatar: "initials" }); await savePhoto(user!.id, "avatar", null); })}>Удалить фото</button>}
      </div>
      <div className={source ? "photoEditor" : "mt-3"}>
        {source && (
          <div className="cropBox">
            {/* eslint-disable-next-line @next/next/no-img-element -- предпросмотр из canvas */}
            {preview && <img src={preview} alt="Так будет выглядеть аватар" className="cropPreview" />}
            <div className="cropControls">
              {slider("Масштаб", "zoom", 1, 3, 0.05)}
              {slider("По горизонтали", "x", -1, 1, 0.02)}
              {slider("По вертикали", "y", -1, 1, 0.02)}
              <div className="flex flex-wrap gap-2">
                <button type="button" className="primary" disabled={busy} onClick={() => void act(async () => {
                  await savePhoto(user!.id, "avatar", toPhoto(cropSquare(source, crop, 320)));
                  await patchProfile({ avatar: "photo" });
                  setSource(null);
                })}>Сохранить аватар</button>
                <button type="button" onClick={() => setSource(null)}>Отмена</button>
              </div>
            </div>
          </div>
        )}
        <p className="formHint">Фото хранится только в этом браузере — никуда не отправляется. На другом устройстве его нужно выбрать заново.</p>
      </div>
    </section>
  );
}
