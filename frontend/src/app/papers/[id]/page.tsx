import { Suspense } from "react";
import { notFound } from "next/navigation";
import { PaperViewerClient } from "@/components/PaperViewerClient";
import {
  QUESTION_PAPERS,
  getPaperById,
  getQuestionsForPaper,
} from "@/data/mockAcademicData";

export function generateStaticParams() {
  return QUESTION_PAPERS.map((paper) => ({ id: paper.id }));
}

async function PaperDetailContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const paper = getPaperById(id);

  if (!paper) {
    notFound();
  }

  const questions = getQuestionsForPaper(paper.id);

  return <PaperViewerClient paper={paper} questions={questions} />;
}

function PaperDetailSkeleton() {
  return (
    <div className="flex-1 flex flex-col">
      <div className="bg-surface-container-lowest border-b border-outline-variant">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 space-y-2">
          <div className="h-7 w-64 bg-surface-container-low rounded-lg animate-pulse" />
          <div className="h-5 w-96 bg-surface-container-low rounded-lg animate-pulse" />
        </div>
      </div>
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-6 h-[520px] bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
          <div className="lg:col-span-6 h-[520px] bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
        </div>
      </main>
    </div>
  );
}

export default function PaperDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<PaperDetailSkeleton />}>
      <PaperDetailContent params={params} />
    </Suspense>
  );
}
