import { SubjectDiscoveryClient } from "@/components/SubjectDiscoveryClient";
import {
  EXTRACTED_QUESTIONS,
  QUESTION_PAPERS,
  SUBJECTS,
} from "@/data/mockAcademicData";

export default function HomePage() {
  return (
    <SubjectDiscoveryClient
      subjects={SUBJECTS}
      papers={QUESTION_PAPERS}
      questions={EXTRACTED_QUESTIONS}
    />
  );
}
