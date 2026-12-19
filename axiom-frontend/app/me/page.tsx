"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AchievementsCard } from "@/components/AchievementsCard";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { GiftsTab } from "@/components/game/GiftsTab";
import { LookTab } from "@/components/game/LookTab";
import { AchievementsTab, CoinsTab } from "@/components/game/OtherTabs";
import { PageTab } from "@/components/game/PageTab";
import { ProfileTabs, TABS, type TabId } from "@/components/game/ProfileTabs";
import type { Act } from "@/components/game/parts";
import { useRequireAuth } from "@/lib/auth";
import { loadCatalogue, refreshGame, useGame, type Catalogue } from "@/lib/game";

/** «Моя страница» — профиль в духе соцсети: обложка, витрина, магазин оформления, подарки (docs/product/my-page.md). */
export default function MePage() {
  return <Suspense fallback={null}><Me /></Suspense>;
}

function Me() {
  const { user, loading } = useRequireAuth();
  const router = useRouter();
  const asked = useSearchParams().get("tab");
  const tab: TabId = TABS.find((t) => t.id === asked && t.id !== "settings")?.id ?? "page";
  const game = useGame();
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tryPrank, setTryPrank] = useState<string | null>(null);

  const userId = user?.id;
  useEffect(() => {
    if (!userId) return;
    setLoaded(false);
    void Promise.allSettled([refreshGame(), loadCatalogue().then(setCatalogue)]).then(() => setLoaded(true));
  }, [userId, attempt]);
  useEffect(() => { setError(null); if (tab !== "page") setTryPrank(null); }, [tab]);

  const act: Act = async (fn) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не получилось. Попробуй ещё раз.");
      return false;
    } finally { setBusy(false); }
  };

  if (loading || !user) return null;
  return (
    <Shell>
      <section className="profilePage">
        <ProfileTabs active={tab} />
        {error && <p role="alert" className="errorBox sticky top-16 z-30 md:top-4">{error}</p>}
        {!game || !catalogue ? (
          loaded ? (
            <div className="profileCard">
              <p>Страница не загрузилась. Проверь интернет.</p>
              <button type="button" className="primary mt-3" onClick={() => setAttempt((n) => n + 1)}>Повторить</button>
            </div>
          ) : <Skeleton lines={8} />
        ) : tab === "look" ? <LookTab game={game} catalogue={catalogue} act={act} busy={busy} />
          : tab === "achievements" ? <AchievementsTab game={game} act={act} busy={busy} />
          : tab === "coins" ? <CoinsTab game={game} catalogue={catalogue} act={act} busy={busy} />
          : tab === "gifts" ? <GiftsTab game={game} catalogue={catalogue} act={act} busy={busy} onTry={(id) => { setTryPrank(id); router.push("/me"); }} />
          : <PageTab game={game} tryPrank={tryPrank} onStopTry={() => setTryPrank(null)} />}
        {tab === "achievements" && game && <div className="own [&>*]:mt-0"><AchievementsCard /></div>}
      </section>
    </Shell>
  );
}
