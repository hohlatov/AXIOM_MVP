import Link from "next/link";
import { Icon } from "./parts";

export const TABS = [
  { id: "page", title: "Моя страница", icon: "user", href: "/me" },
  { id: "look", title: "Оформление", icon: "palette", href: "/me?tab=look" },
  { id: "achievements", title: "Достижения", icon: "trophy", href: "/me?tab=achievements" },
  { id: "coins", title: "Коины", icon: "coin", href: "/me?tab=coins" },
  { id: "gifts", title: "Подарки", icon: "gift", href: "/me?tab=gifts" },
  { id: "settings", title: "Настройки", icon: "list", href: "/account" },
] as const;
export type TabId = (typeof TABS)[number]["id"];

export function ProfileTabs({ active }: { active: TabId }) {
  return (
    <nav className="profileTabs" aria-label="Профиль">
      {TABS.map((t) => (
        <Link key={t.id} href={t.href} scroll={false} aria-current={t.id === active ? "page" : undefined} className={t.id === active ? "gb active" : "gb"}>
          <Icon name={t.icon} size={17} /><span>{t.title}</span>
        </Link>
      ))}
    </nav>
  );
}
