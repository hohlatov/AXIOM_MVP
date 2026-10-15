import { ParentTokenPage } from "@/components/ParentTokenPage";

export default function ParentUnsubscribePage() {
  return (
    <ParentTokenPage action="unsubscribe" title="Отписаться от отчётов" button="Не получать отчёты"
      text="Отчёты о подготовке больше не будут приходить, а ваша почта будет удалена из аккаунта ученика." />
  );
}
