"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function TopNavBar() {
  const pathname = usePathname();
  const isPapersRoute = pathname.startsWith("/papers");
  const isAdminRoute = pathname.startsWith("/admin");

  return (
    <header className="bg-surface-container-lowest sticky top-0 z-30 border-b border-outline-variant">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex justify-between items-center w-full">
        <Link
          href="/"
          className="flex flex-col sm:flex-row sm:items-baseline sm:gap-3 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2 rounded-lg"
        >
          <span className="text-headline-sm font-semibold text-primary">
            Vidyapeethh
          </span>
          <span className="text-label-md text-on-surface-variant hidden sm:inline">
            MAKAUT B.Tech PYQ &amp; Syllabus Prep
          </span>
        </Link>

        <nav aria-label="Primary Navigation" className="flex items-center gap-6 sm:gap-8">
          <Link
            href="/"
            aria-current={!isPapersRoute && !isAdminRoute ? "page" : undefined}
            className={
              !isPapersRoute && !isAdminRoute
                ? "text-primary text-label-lg border-b-2 border-primary pb-1 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                : "text-on-surface-variant text-label-lg pb-1 border-b-2 border-transparent hover:text-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
            }
          >
            Browse Subjects
          </Link>
          <Link
            href="/papers"
            aria-current={isPapersRoute ? "page" : undefined}
            className={
              isPapersRoute
                ? "text-primary text-label-lg border-b-2 border-primary pb-1 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                : "text-on-surface-variant text-label-lg pb-1 border-b-2 border-transparent hover:text-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
            }
          >
            Question Papers
          </Link>
          <Link
            href="/admin"
            aria-current={isAdminRoute ? "page" : undefined}
            className={
              isAdminRoute
                ? "text-primary text-label-lg border-b-2 border-primary pb-1 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                : "text-on-surface-variant text-label-lg pb-1 border-b-2 border-transparent hover:text-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
            }
          >
            Admin
          </Link>
        </nav>
      </div>
    </header>
  );
}
