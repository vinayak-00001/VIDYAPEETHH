import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-16 flex items-center justify-center">
      <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full text-center space-y-4">
        <span className="inline-block px-2.5 py-1 rounded-lg bg-surface-container-low text-on-surface-variant text-label-sm tabular-nums">
          404
        </span>
        <h1 className="text-headline-md text-on-surface">Page not found</h1>
        <p className="text-body-md text-on-surface-variant">
          The requested subject or question paper could not be found in the current library.
        </p>
        <div className="pt-2">
          <Link
            href="/"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
          >
            Browse Subjects
          </Link>
        </div>
      </div>
    </main>
  );
}
