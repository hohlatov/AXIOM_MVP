"""Берёт из styles.css Валентины правила, нужные редакторам, и ограничивает их обёрткой .ve.
usage (из axiom-frontend/):
    python scripts/scope_editors_css.py <её>/src/styles.css components/oge/editors/editors.css \
        components/oge/editors/*.jsx <её>/src/components/SecondPartWorkspace.jsx"""
import colorsys
import re
import sys

src, out, *editors = sys.argv[1:]
css = re.sub(r"/\*.*?\*/", "", open(src, encoding="utf-8").read(), flags=re.S)

used = set()
for path in editors:
    text = open(path, encoding="utf-8").read()
    for m in re.finditer(r"className=(\"[^\"]*\"|\{`[^`]*`\}|\{[^}]*\})", text):
        used.update(re.findall(r"[A-Za-z_][\w-]*", m.group(1)))
    used.update(re.findall(r"['\"]([a-z][\w-]*)['\"]", text))   # классы в тернарниках и строках
# Элементы внутри редакторов.
ELEMENTS = {"button", "input", "select", "textarea", "svg", "math-field", "label", "small", "h1", "h2", "h3", "h4", "code", "b", "details", "summary", "ul", "li", "p"}
DROP = {"body", "main", "html", "*"}


def keep(selector: str) -> bool:
    classes = re.findall(r"\.([A-Za-z_][\w-]*)", selector)
    if classes:
        return all(c in used for c in classes)
    tags = re.findall(r"(?:^|[\s>+~])([a-z][\w-]*)", selector)
    return bool(tags) and all(t in ELEMENTS for t in tags) and not any(t in DROP for t in tags)


def scope(selector: str) -> str:
    return ", ".join(f".ve {s.strip()}" for s in selector.split(",") if s.strip() and keep(s.strip()))


def rules(block: str):
    i = 0
    while i < len(block):
        j = block.find("{", i)
        if j < 0:
            return
        head = block[i:j].strip()
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(block[k], 0)
            k += 1
        yield head, block[j + 1:k - 1]
        i = k


lines, kept, dropped = [], 0, 0
for head, body in rules(css):
    if head.startswith("@media"):
        inner = [f"  {scope(h)}{{{b.strip()}}}" for h, b in rules(body) if scope(h)]
        if inner:
            lines.append(head + "{\n" + "\n".join(inner) + "\n}")
            kept += len(inner)
    elif head.startswith("@"):
        continue
    else:
        s = scope(head)
        if s:
            lines.append(f"{s}{{{body.strip()}}}")
            kept += 1
        else:
            dropped += 1


def token(prop: str, hexcolor: str) -> str:
    """Цвет её светлой темы → наш токен (тема «Пульт», тёмная по умолчанию, есть светлая)."""
    h = hexcolor.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    hue *= 360
    bg = prop.startswith("background") or prop == "fill"
    if sat < 0.3 or light > 0.97 or light < 0.03:
        if light >= 0.95:
            return "rgb(var(--on-signal))" if prop == "color" else "rgb(var(--card))"
        if light >= 0.9:
            return "rgb(var(--raised))" if bg else "rgb(var(--hairline))"
        if light >= 0.75:
            return "rgb(var(--hairline))"
        if light >= 0.35:
            return "rgb(var(--muted))"
        return "rgb(var(--signal))" if prop.startswith("background") else "rgb(var(--ink))"
    pale = light > 0.85
    if 250 <= hue <= 300 or 200 <= hue < 250:
        return "rgb(var(--ai) / .14)" if pale else "rgb(var(--ai))"
    if 150 <= hue < 200:
        return "rgb(var(--signal-soft))" if pale else "rgb(var(--sigtext))"
    if 15 <= hue < 60:
        return "rgb(var(--warn-soft))" if pale else "rgb(var(--warn))"
    return "rgb(var(--brick-soft))" if pale else "rgb(var(--brick))"


def retheme(decls: str) -> str:
    out = []
    for d in decls.split(";"):
        if ":" not in d:
            out.append(d)
            continue
        prop, value = d.split(":", 1)
        p = prop.strip().lower()
        value = re.sub(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", lambda m: token(p, m.group(0)), value)
        value = re.sub(r"\bwhite\b", lambda m: token(p, "#ffffff"), value) if p != "white-space" else value
        value = re.sub(r"\bblack\b", lambda m: token(p, "#000000"), value)
        out.append(f"{prop}:{value}")
    return ";".join(out)


lines = [re.sub(r"\{([^{}]*)\}", lambda m: "{" + retheme(m.group(1)) + "}", ln) for ln in lines]
header = ("/* Сгенерировано из styles.css сервиса Валентины (scripts/scope_editors_css.py, docs/architecture/valentina-ui-migration.md):\n"
          "   только правила редакторов, под обёрткой .ve, цвета переведены на токены темы. Руками не править. */\n")
open(out, "w", encoding="utf-8", newline="\n").write(header + "\n".join(lines) + "\n")
print("kept", kept, "dropped", dropped, "classes used", len(used))
