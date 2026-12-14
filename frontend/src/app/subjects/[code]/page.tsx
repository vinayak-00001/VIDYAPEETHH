import { Suspense } from "react";
import { SubjectExplorerClient } from "@/components/SubjectExplorerClient";

async function SubjectExplorerContent({
  params,
}: {
  params: Promise<{ code: string }>;
}) {
  const { code } = await params;
  return <SubjectExplorerClient subjectCode={decodeURIComponent(code)} />;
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
