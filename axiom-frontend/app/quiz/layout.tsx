import type { ReactNode } from "react";
import { publicMetadata } from "@/lib/site";

// Сама страница клиентская и описание отдать не может
export const generateMetadata = () => publicMetadata("/quiz");

export default function QuizLayout({ children }: { children: ReactNode }) {
  return children;
}
