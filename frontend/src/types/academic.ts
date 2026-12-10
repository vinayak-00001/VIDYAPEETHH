export type BranchCode = "CSE" | "AIML" | "IT" | "ECE" | string;

export type SemesterNumber = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8;

export type ExamType = "End Sem" | "Mid Sem" | "Supplementary" | string;

export interface SubjectOffering {
  branch: BranchCode;
  semester: SemesterNumber;
  offeringCode?: string;
}

export interface SyllabusModule {
  id: string;
  subjectCode: string;
  order: number;
  title: string;
}

export interface Subject {
  code: string;
  name: string;
  offerings: SubjectOffering[];
  storedPapersCount: number;
}

export interface PaperQuestionLine {
  numberLabel: string;
  text: string;
  marks?: number;
}

export interface PaperSection {
  title: string;
  instruction?: string;
  items: PaperQuestionLine[];
}

export interface PaperPageContent {
  pageNumber: number;
  headerNote?: string;
  universityHeader?: {
    university: string;
    paperCode: string;
    subjectTitle: string;
    timeAllotted: string;
    fullMarks: number;
    generalInstruction: string;
  };
  sections: PaperSection[];
  isEndOfPaper?: boolean;
}

export interface QuestionPaper {
  id: string;
  subjectCode: string;
  subjectName: string;
  relatedSubjectCode: string;
  branch: BranchCode;
  semester: SemesterNumber;
  examType: ExamType;
  year: number;
  session?: string;
  timeAllotted: string;
  fullMarks: number;
  pdfFileName: string;
  pages: PaperPageContent[];
}

export interface AiAnswerSection {
  heading?: string;
  body: string;
  bullets?: string[];
}

export interface AiGeneratedAnswer {
  structuredForMarks: number;
  sections: AiAnswerSection[];
}

export type VerificationStatus =
  | "verified"
  | "high-confidence-topic-match";

export interface ExtractedQuestion {
  id: string;
  paperId: string;
  pageNumber: number;
  subjectCode: string;
  moduleId: string;
  moduleTitle: string;
  questionNumber: string;
  marks: number;
  text: string;
  sourceBranch: BranchCode;
  sourceSemester: SemesterNumber;
  sourceExamType: ExamType;
  sourceYear: number;
  verificationStatus: VerificationStatus;
  appearedPaperIds: string[];
  aiAnswer?: AiGeneratedAnswer;
}
