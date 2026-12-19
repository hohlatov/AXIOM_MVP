/**
 * Реквизиты оператора персональных данных и версии юридических текстов.
 *
 * Версия согласия сохраняется у пользователя при регистрации (users.consent_version): по ней видно, с каким
 * текстом он согласился. Меняете смысл /consent или /privacy — поднимите версию (дата редакции) и здесь,
 * и в backend (CONSENT_VERSION в app/core/legal.py).
 */
export const OPERATOR = {
  // Оператор — физическое лицо (пилот до регистрации юрлица/ИП)
  name: "Хохлатов Александр Игоревич",
  email: "axiom-mvp@mail.ru",
};

export const CONSENT_VERSION = "2026-12-19.2";
export const LEGAL_UPDATED = "19 декабря 2026 г.";
