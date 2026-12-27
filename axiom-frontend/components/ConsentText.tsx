import Link from "next/link";

/** Подпись галочки согласия — одна для регистрации по почте и через VK ID. Документы открываются в новой вкладке,
 * чтобы не терять заполненную форму. */
export function ConsentText() {
  const doc = "underline hover:text-sigtext";
  return (
    <span>
      Я родитель/законный представитель ученика и даю{" "}
      <Link href="/consent" target="_blank" className={doc}>согласие на обработку его персональных данных</Link>, либо
      ученику уже исполнилось 14 лет и он действует с ведома родителя. С{" "}
      <Link href="/privacy" target="_blank" className={doc}>политикой обработки персональных данных</Link> ознакомлен.
    </span>
  );
}
