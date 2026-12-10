import { Suspense } from "react";
import { notFound } from "next/navigation";
import { SubjectExplorerClient } from "@/components/SubjectExplorerClient";
import {
  QUESTION_PAPERS,
  SUBJECTS,
  getModulesForSubject,
  getQuestionsForSubject,
  getSubjectByCode,
} from "@/data/mockAcademicData";

export function generateStaticParams() {
  const codes = new Set<string>();
  SUBJECTS.forEach((subject) => {
    codes.add(subject.code);
    subject.offerings.forEach((offering) => {
      if (offering.offeringCode) {
        codes.add(offering.offeringCode);
      }
    });
  });
  return Array.from(codes).map((code) => ({ code }));
}

async function SubjectExplorerContent({
  params,
}: {
  params: Promise<{ code: string }>;
}) {
  const { code } = await params;
  const subject = getSubjectByCode(code);

  if (!subject) {
    notFound();
  }

  const modules = getModulesForSubject(subject.code);
  const questions = getQuestionsForSubject(subject.code);

  return (
    <SubjectExplorerClient
      subject={subject}
      modules={modules}
      questions={questions}
      papers={QUESTION_PAPERS}
    />
  );
}

function SubjectExplorerSkeleton() {
  return (
    <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-8">
      <div className="pb-6 border-b border-outline-variant space-y-2">
        <div className="h-5 w-48 bg-surface-container-low rounded-lg animate-pulse" />
        <div className="h-8 w-80 bg-surface-container-low rounded-lg animate-pulse" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-6">
        <div className="lg:col-span-3 h-64 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
        <div className="lg:col-span-9 space-y-4">
          <div className="h-48 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
          <div className="h-40 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
        </div>
      </div>
    </main>
  );
}

export default function SubjectExplorerPage({
  params,
}: {
  params: Promise<{ code: string }>;
}) {
  return (
    <Suspense fallback={<SubjectExplorerSkeleton />}>
      <SubjectExplorerContent params={params} />
    </Suspense>
  );
}
