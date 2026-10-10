import { redirect } from "next/navigation";

/** «Свободная практика» заменена «Навыками» (docs/architecture/valentina-ui-migration.md, фаза 3): старые ссылки
 *  и закладки ведут туда же. API тренажёра (/api/v1/trainer) остаётся — на нём работают занятия и журнал ошибок. */
export default function TrainerPage() {
  redirect("/skills");
}
