"""Собирает components/game/valentina.css из стилей Валентины (frontend/src/game/game.css и components/SocialGifts.css).

    python scripts/port-valentina-css.py <game.css> <SocialGifts.css> > components/game/valentina.css

Правила остаются её: меняются только вещи, без которых стили не работают у нас. Наши дополнения — в game.css рядом.
"""
import re
import sys

game, gifts = (open(p, encoding="utf-8").read() for p in sys.argv[1:3])

# Раздел «Задачи по темам» и панели её экранов практики у нас свои
css = re.sub(r"/\* -+ задачи по темам -+ \*/.*?(?=/\* -+ профиль: вкладки)", "", game, flags=re.S)
# …но эта строка — часть списка стеклянных карточек: убираем только первые селекторы, остальные нужны
css = css.replace(".appShell .practiceTabs button,.appShell .examToolbar,.appShell .topicsSidebar,.appShell .topicsEmpty,.appShell .topicsHeader,.appShell .profileCard", ".appShell .profileCard")
css = "\n".join(line for line in css.splitlines() if not line.startswith((".appShell .practiceTabs", ".appShell .examToolbar")))
css += "\n/* ---------- подарки ---------- */\n" + gifts
# Пакости переделаны в Cover.tsx: у неё подписи наезжают на ник на телефоне
css = re.sub(r"/\* Захваты меняют.*?(?=@media\(max-width:560px\))", "", css, flags=re.S)
css = re.sub(r"\.appShell \.profilePage\.prank-pink [^{}]*\{[^{}]*\}", "", css)

# Темы: у нас html[data-theme=light], а фон html/body задаёт app/globals.css
css = re.sub(r"html\[data-mode=\w+\][^{}]*\{[^{}]*\}\n?", "", css)
css = css.replace(".appShell.theme-dark", ".appShell").replace(".appShell.theme-light", "html[data-theme=light] .appShell")
# Переходы у нас — ссылки <a class="gb">: выглядят как её кнопки, специфичность та же.
# Внутри .own — наши готовые карточки со своими кнопками, их не трогаем
css = re.sub(r"(?<![=\w\[-])button(?![\w=\]-])(?=[^{}]*\{)", ":is(button:not(:where(.own *)),:where(a.gb))", css)
# Меню на планшете — узкая колонка с 768 px (как остальные экраны), телефон — до 767 px
css = css.replace("min-width:901px", "min-width:768px").replace("max-width:900px", "max-width:767px")
# Подписи в узком меню скрыты глазом, но не от программы чтения с экрана
css = css.replace(
    ":is(.navBrand span,.navList :is(button:not(:where(.own *)),:where(a.gb)) span,.navProfile>span,.navStats .gPoints,.navStreakWord){display:none}",
    ":is(.navBrand span,.navList :is(button:not(:where(.own *)),:where(a.gb)) span:not(.gIcon),.navProfile>span:not(.gAvatar),.navStats .gPoints,.navStreakWord)"
    "{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}")

print("/* Собрано scripts/port-valentina-css.py из интерфейса Валентины (коммит 998a402). Руками не править: наши правки — в game.css. */")
print(css.strip())
