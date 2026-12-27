"""Каталог «Моей страницы»: оформление, титулы, достижения, задания дня, стикеры и пакости.

Перенесено из интерфейса Валентины (frontend/src/game, backend/app/social_gifts.py, коммит bf6a585) и подогнано под наши
данные: уровень — наш (по опыту, app/core/progress.py), вместо её «Задач по темам» — Пятиминутка. Цены и условия держит
сервер; как предмет выглядит (цвет, обои, рамка) — знает фронтенд (lib/look.ts, lib/wallpapers.ts) по тому же id.
"""
from dataclasses import dataclass

# --- Оформление ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    price: int = 0            # 0 — бесплатно
    level: int = 1            # с какого уровня можно купить
    achievement: str | None = None   # открывается достижением, а не коинами


def _items(prefix: str, rows: list[tuple]) -> list[Item]:
    return [Item(f"{prefix}.{name}", title, price, level) for name, title, price, level in rows]


ACCENTS = _items("accent", [
    ("flow", "Синий Flow", 0, 1), ("violet", "Фиолетовый", 0, 1), ("blue", "Синий", 0, 1), ("teal", "Бирюзовый", 0, 1),
    ("pink", "Розовый", 120, 1), ("orange", "Оранжевый", 120, 1), ("red", "Красный", 150, 2), ("cyan", "Циан", 200, 3),
    ("lime", "Лайм", 250, 4),
    ("mono", "Монохром", 300, 5), ("gold", "Золото", 500, 8),
])
WALLS = _items("wall", [
    ("photo", "Своё фото", 0, 1), ("graphite", "Графит", 0, 1), ("midnight", "Полночь", 0, 1), ("grid", "Сетка", 0, 1),
    ("topo", "Топография", 0, 1), ("fog", "Туман", 0, 1), ("paper", "Бумага", 100, 1), ("waves", "Волны", 150, 1),
    ("formulas", "Формулы", 200, 2), ("dawn", "Рассвет", 200, 2), ("neon", "Неон", 250, 3), ("aurora", "Аврора", 400, 5),
    ("prism", "Призма", 500, 6), ("synthwave", "Синтвейв", 600, 8), ("cosmos", "Космос", 900, 12),
])
NO_WALL = Item("wall.none", "Без обоев")
FRAMES = _items("frame", [
    ("none", "Без рамки", 0, 1), ("line", "Тонкая", 0, 1), ("glow", "Неоновое свечение", 150, 2),
    ("holo", "Голограмма", 400, 5), ("gold", "Золото", 450, 8), ("fire", "Пламя", 500, 8), ("glitch", "Глитч", 600, 10),
])
NAME_STYLES = _items("name", [
    ("plain", "Обычный", 0, 1), ("accent", "Цвет акцента", 0, 1), ("gradient", "Градиент", 150, 2), ("code", "Код", 150, 2),
    ("glow", "Свечение", 200, 3), ("chrome", "Хром", 300, 5), ("gold", "Золото", 400, 7), ("rainbow", "Переливы", 600, 10),
])
TITLES = [
    Item("title.level", "Звание по уровню"),
    *(Item(f"title.{i}", t, achievement=a) for i, t, a in [
        ("first", "Первопроходец", "first_lesson"), ("clean", "Чистая работа", "clean_10"), ("sniper", "Снайпер", "clean_25"),
        ("discipline", "Железная дисциплина", "streak_7"), ("marathon", "Марафонец", "streak_30"),
        ("hard", "Не боюсь сложного", "hard_25"), ("part2", "Вторая часть мне по силам", "part2_first"),
        ("part1", "Первая часть закрыта", "all_part1"), ("all25", "Все 25 номеров", "all_numbers"),
        ("thousand", "Тысячник", "tasks_1000")]),
    *_items("title", [("night", "Ночной решатель", 150, 2), ("nocalc", "Без калькулятора", 200, 3),
                      ("quiet", "Тихий гений", 250, 4), ("formulas", "Гений формул", 350, 6), ("master", "Мастер ОГЭ", 800, 12)]),
]
EFFECTS = _items("effect", [
    ("none", "Без эффекта", 0, 1), ("grain", "Зерно", 100, 1), ("pulse", "Пульс", 150, 2), ("shimmer", "Перелив", 220, 4),
    ("scan", "Сканлайны", 250, 4), ("aurora", "Северное сияние", 500, 8),
])

# Слот → предметы. Обои покупаются один раз и годятся и на фон страниц, и на обложку.
SLOTS: dict[str, tuple[str, list[Item]]] = {
    "accent": ("Цвет акцента", ACCENTS),
    "page_wallpaper": ("Обои всей страницы", [*WALLS, NO_WALL]),
    "wallpaper": ("Фон за аватаркой", WALLS),
    "frame": ("Рамка аватара", FRAMES),
    "name_style": ("Стиль ника", NAME_STYLES),
    "title": ("Титул под ником", TITLES),
    "effect": ("Эффект обложки", EFFECTS),
}
ITEMS: dict[str, Item] = {i.id: i for _, items in SLOTS.values() for i in items}
DEFAULT_LOOK = {"accent": "accent.flow", "page_wallpaper": "wall.none", "wallpaper": "wall.midnight", "frame": "frame.line",
                "name_style": "name.plain", "title": "title.level", "effect": "effect.none"}
WIDGETS = ("level", "coins", "streak", "tasks", "lessons", "achievements", "goal", "numbers")
DEFAULT_WIDGETS = ["level", "streak", "tasks", "lessons", "achievements", "goal"]

LEVEL_TITLES = [(1, "Новичок"), (3, "Ученик"), (5, "Исследователь"), (8, "Решатель"), (12, "Знаток"), (16, "Мастер задач"),
                (20, "Эксперт ОГЭ"), (25, "Магистр математики"), (30, "Легенда AXIOM")]

# Заморозка сохраняет серию за пропущенный день. В её второй версии магазин их потерял (осталась только логика).
FREEZE_ID, FREEZE_PRICE, FREEZE_LIMIT = "freeze", 60, 3


def level_title(level: int) -> str:
    return [t for at, t in LEVEL_TITLES if at <= level][-1]


# --- Достижения: id, название, условие, иконка, коины, цель, счётчик (app/core/game.Stats) ---------------------------


@dataclass(frozen=True)
class AchievementDef:
    id: str
    title: str
    text: str
    icon: str
    coins: int
    target: int
    metric: str


ACHIEVEMENTS = [AchievementDef(*row) for row in [
    ("first_task", "Первый шаг", "Реши первую задачу верно", "spark", 20, 1, "correct"),
    ("tasks_50", "Полсотни", "50 верно решённых задач", "stack", 50, 50, "correct"),
    ("tasks_200", "Двести задач", "200 верно решённых задач", "stack", 100, 200, "correct"),
    ("tasks_1000", "Тысяча задач", "1000 верно решённых задач", "trophy", 300, 1000, "correct"),
    ("placement", "Знаю свой уровень", "Пройди входную проверку", "compass", 100, 1, "placement"),
    ("first_lesson", "Первый урок", "Пройди урок до конца", "book", 30, 1, "lessons"),
    ("lessons_10", "Десять уроков", "Пройди 10 уроков", "book", 100, 10, "lessons"),
    ("lessons_30", "Тридцать уроков", "Пройди 30 уроков", "books", 250, 30, "lessons"),
    ("review_3", "Ничего не забываю", "Повтори 3 пройденные темы", "repeat", 60, 3, "reviews"),
    ("streak_3", "Три дня подряд", "Занимайся 3 дня подряд", "flame", 30, 3, "best_streak"),
    ("streak_7", "Неделя без пропусков", "Занимайся 7 дней подряд", "flame", 70, 7, "best_streak"),
    ("streak_14", "Две недели", "Занимайся 14 дней подряд", "flame", 120, 14, "best_streak"),
    ("streak_30", "Месяц подряд", "Занимайся 30 дней подряд", "flame", 250, 30, "best_streak"),
    ("streak_100", "Сто дней", "Занимайся 100 дней подряд", "crown", 600, 100, "best_streak"),
    ("clean_10", "Чистая работа", "10 задач подряд с первой попытки без подсказок", "target", 60, 10, "best_clean"),
    ("clean_25", "Снайпер", "25 задач подряд с первой попытки без подсказок", "target", 150, 25, "best_clean"),
    ("hard_25", "Не боюсь сложного", "Реши 25 сложных задач", "mountain", 100, 25, "hard"),
    ("part2_first", "Вторая часть", "Реши задание второй части (20–25)", "pen", 60, 1, "part2"),
    ("all_part1", "Вся первая часть", "Реши верно задания каждого номера 1–19", "grid", 200, 19, "numbers_part1"),
    ("all_numbers", "Все 25 номеров", "Реши верно задания всех номеров ОГЭ", "medal", 300, 25, "numbers_total"),
    ("quests_1", "Задания дня", "Выполни все задания дня", "check", 20, 1, "quest_days"),
    ("quests_7", "Семь идеальных дней", "Выполни все задания дня 7 раз", "calendar", 150, 7, "quest_days"),
    ("level_5", "Уровень 5", "Достигни 5-го уровня", "star", 0, 5, "level"),
    ("level_10", "Уровень 10", "Достигни 10-го уровня", "star", 0, 10, "level"),
    ("level_20", "Уровень 20", "Достигни 20-го уровня", "crown", 0, 20, "level"),
    ("first_purchase", "Обновка", "Купи что-нибудь в магазине", "bag", 10, 1, "purchases"),
    ("profile", "Моя страница", "Заполни ник и девиз", "user", 10, 1, "profile"),
]]


# --- Задания дня --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class QuestDef:
    title: str
    text: str
    metric: str
    target: int
    coins: int
    href: str


QUESTS = {
    "lesson": QuestDef("Пройди урок", "Урок подобран по твоим ошибкам и пройденным темам", "lessons", 1, 40, "/lessons"),
    "correct": QuestDef("Реши верно 8 задач", "Подойдут задачи из любого раздела", "correct", 8, 25, "/practice"),
    "skills": QuestDef("Реши 5 задач в тренажёре", "От простого к сложному", "skill", 5, 25, "/practice"),
    "daily": QuestDef("Пройди Пятиминутку", "5 коротких заданий", "daily", 1, 25, "/daily"),
    "oge": QuestDef("Реши 3 задания ОГЭ", "Вариант или тренировка по номерам", "oge", 3, 30, "/oge"),
    "hard": QuestDef("Реши 2 сложные задачи", "Третий уровень сложности", "hard", 2, 35, "/practice"),
    "clean": QuestDef("Реши 3 задачи подряд с первой попытки", "Без подсказок", "clean_run", 3, 30, "/practice"),
    "fix": QuestDef("Исправь ошибку", "Реши верно там, где раньше не сошлось", "fixed", 1, 20, "/mistakes"),
    "minutes": QuestDef("Позанимайся 20 минут", "Считается время за заданиями", "minutes", 20, 25, "/path"),
}
QUEST_POOLS = (("lesson", "daily"), ("correct", "skills", "oge", "hard"), ("clean", "fix", "minutes"))
QUESTS_BONUS = 50

# Что показать во вкладке «Коины»
RULES = [
    ("Задача уровня 1 / 2 / 3 решена верно", "5 / 8 / 12"),
    ("Задание 1–19 из варианта ОГЭ", "8"),
    ("С первой попытки и без подсказок", "+3"),
    ("С подсказкой или частично верно", "половина"),
    ("Задание второй части", "15 за каждый балл"),
    ("Урок пройден (повторение)", "40 (25)"),
    ("Пятиминутка пройдена", "15"),
    ("Задание дня", "20–40"),
    ("Все задания дня", f"+{QUESTS_BONUS}"),
    ("Достижение", "10–600"),
]

# --- Стикеры и пакости --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GiftItem:
    id: str
    kind: str       # sticker | prank
    title: str
    emoji: str
    caption: str
    price: int


GIFTS = {row[0]: GiftItem(*row) for row in [
    ("sticker.cat", "sticker", "Кот с калькулятором", "🐱", "Сейчас посчитаю", 30),
    ("sticker.capy", "sticker", "Капибара спокойствия", "🦫", "Без паники. Решаем.", 40),
    ("sticker.frog", "sticker", "Математическая жаба", "🐸", "Ква-дратное уравнение", 40),
    ("sticker.rescue", "sticker", "Спас перед контрольной", "🛟", "Спасибо, что объяснил", 50),
    ("sticker.brain", "sticker", "Мозг команды", "🧠", "IQ покинул чат", 60),
    ("sticker.fire", "sticker", "Разнос", "🔥", "Слишком хорош", 60),
    ("sticker.legend", "sticker", "Легенда", "👑", "Вывез этот ОГЭ", 80),
    ("sticker.ufo", "sticker", "Неземной результат", "🛸", "С другой планеты", 100),
    ("prank.pink", "prank", "Розовый захват", "🎀", "Профиль в розовом, сердечки и блёстки.", 80),
    ("prank.npc", "prank", "Режим NPC", "🎮", "Нажми E, чтобы поговорить. Квестов пока нет.", 80),
    ("prank.clown", "prank", "Клоунская лицензия", "🤡", "Новый образ и официальная лицензия клоуна.", 90),
    ("prank.potato", "prank", "Картофикация", "🥔", "Вместо аватарки — картофель. Теперь ты клубень.", 100),
    ("prank.wanted", "prank", "Мемный розыск", "🚨", "Разыскивается за деление на ноль.", 100),
    ("prank.mystery", "prank", "Чёрный ящик", "📦", "Одна из семи пакостей. Что выпадет — узнает друг.", 110),
    ("prank.sigma", "prank", "Кринж-обложка", "🐺", "Волки, огонь и «Сигма на минималках».", 120),
    ("prank.takeover", "prank", "Захват трона", "🏴", "Профиль временно захвачен отправителем.", 150),
]}
MYSTERY = "prank.mystery"
MYSTERY_POOL = [g.id for g in GIFTS.values() if g.kind == "prank" and g.id != MYSTERY]
