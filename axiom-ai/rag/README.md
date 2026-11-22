# AXIOM RAG

RAG-материалы хранятся отдельно от исходных учебников. Исходные PDF нельзя добавлять в публичный Space.

## Роли источников

- `subject`: математическая теория, определения, формулы и разобранные задачи ОГЭ;
- `pedagogy`: методика объяснения, вопросы ученику, способы развития рассуждений;
- `assessment`: критерии проверки и диагностика ошибок.

Учебник И. В. Шадриной относится к роли `pedagogy`: он используется для выбора способа объяснения, но не как источник эталонного математического ответа для 9 класса.

## Конвейер

1. PDF рендерится постранично в PNG.
2. `scripts/ocr_pdf.py` создаёт русский OCR через Tesseract, не копируя исходный PDF в проект.
3. Текст очищается и разбивается по смысловым заголовкам.
4. Каждый фрагмент получает источник, страницу, роль и педагогические теги.
5. Только подготовленные фрагменты передаются в векторное хранилище.

## Формат фрагмента

См. `schema/chunk.schema.json`. Поля `source.page_start` и `source.page_end` обязательны, чтобы AI мог показывать проверяемую ссылку на источник.

## Предметные источники (роль `subject`)

Репетитор опирается на фрагменты учебников при объяснении тем (`backend/app/subject_rag.py`): поиск ограничен темой
ученика, фрагменты попадают в промпт с указанием раздела и страницы, а в ответе — источник «Учебник: …».
Используются только тексты в общественном достоянии или под свободной лицензией без ограничений NC/ND (паспорта в `sources/`):

- А. П. Киселёв, «Элементарная геометрия» — CC0, LaTeX с arXiv (`scripts/build_kiselev_geometry.py`);
- А. П. Киселёв, «Элементы алгебры и анализа», ч. 1, 1928 — общественное достояние, текст переписан по скану (`scripts/build_kiselev_algebra.py`);
- А. Шень, «Геометрия в задачах», 4-е изд., МЦНМО, 2020 — CC BY 4.0, PDF с HAL (`scripts/build_shen_geometry.py`);
- OpenStax, «Statistics» (B. Illowsky, S. Dean et al.), главы 1–3 — CC BY 4.0, CNXML с GitHub, на английском без перевода
  (`scripts/build_openstax_statistics.py`); репетитор пересказывает такие фрагменты по-русски.

Современные учебники (Макарычев, Мордкович, Мерзляк, Атанасян), переиздания с охраняемыми дополнениями и материалы
под некоммерческими лицензиями (например, OpenStax «Contemporary Mathematics», CC BY-NC-SA) не используются.

### Атрибуция (CC BY 4.0)

- Фрагменты из книги: А. Шень. Геометрия в задачах. 4-е изд. М.: МЦНМО, 2020. https://hal-lirmm.ccsd.cnrs.fr/lirmm-03059734.
  Лицензия CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Изменения: текст извлечён из PDF, разбит на фрагменты,
  формулы записаны в строку, рисунки не включены, исправлена одна опечатка издания (с пометкой «Ред.»).
- Fragments from: Statistics by Barbara Illowsky, Susan Dean et al., OpenStax (Rice University). Access for free at
  https://openstax.org/details/books/statistics. Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
  Changes: chapters 1–3 split into fragments, MathML written inline, dollar amounts written as USD, figures and unsolved exercises omitted. The OpenStax name
  and logo are not covered by the license.

Сборка индекса без torch (ONNX-версия той же модели, векторы совпадают с sentence-transformers):

    python rag/scripts/build_subject_index.py rag/chunks/kiselev_geometry.jsonl rag/chunks/kiselev_algebra.jsonl \
        rag/chunks/shen_geometry.jsonl rag/chunks/openstax_statistics.jsonl
