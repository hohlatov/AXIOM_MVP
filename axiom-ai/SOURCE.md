# Источник

Копия backend из https://huggingface.co/spaces/valentinashumakova/axiom-ai-agent
Коммит: 1b2d8711090a056fb3f98302881cb55fedfb4e49 (снимок от 2026-10-05). Скопированы backend/ и README (как README.original.md).
Не скопированы: frontend/ и Dockerfile (собирает фронт и torch для HF Space; свой Dockerfile — фаза 0).

Лицензия в исходном репозитории не указана — условия использования не выяснены
(см. docs/architecture/ai-integration.md, раздел 11).

Правки контента и кода вносим согласованно с Валентиной; план — docs/architecture/ai-integration.md.

Обновления базы знаний (data/kb) из её Space:
- 10.10.2026 — до коммита 262d201 (банк навыков, фаза 3).
- 17.10.2026 — коммит 886b67b (12.10): +84 проверенных задания в «Натуральные и целые числа», «Степени»,
  «Квадратные корни» (номера ОГЭ 7 и 8). Код сервиса в этом коммите не менялся.
- 26.10.2026 — коммит bbdd27d (23.10): база знаний, банк tasks_1-25, новые модули практики
  (/api/practice/bank/*) и диагностики (/api/diagnostics/*, data/diagnostics). Наши правки сохранены
  слиянием (main.py, schemas.py, skills.py). Её модули вызывали OpenAI напрямую; подключены к нашему
  адаптеру llm.py через chat_client (провайдер GigaChat). Свои тесты не проходят 2 (test_curriculum_links,
  навыки number_line_* без примеров): это данные БЗ, передать Валентине.
