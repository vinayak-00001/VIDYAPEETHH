import { PapersDirectoryClient } from "@/components/PapersDirectoryClient";
import {
  EXTRACTED_QUESTIONS,
  QUESTION_PAPERS,
} from "@/data/mockAcademicData";

export default function PapersDirectoryPage() {
  return (
    <PapersDirectoryClient
      papers={QUESTION_PAPERS}
      questions={EXTRACTED_QUESTIONS}
    />
  );
}
