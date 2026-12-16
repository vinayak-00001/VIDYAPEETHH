"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { subscribeServerWakeup } from "@/lib/api";

export function ServerWakeupBanner() {
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    return subscribeServerWakeup(setWaking);
  }, []);

  if (!waking) {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="bg-amber-50 border-b border-amber-200 text-amber-950 px-4 py-2 text-body-sm"
    >
      <div className="max-w-7xl mx-auto flex items-center justify-center gap-2 text-center">
        <RefreshCw className="w-4 h-4 animate-spin shrink-0 text-amber-700" aria-hidden="true" />
        <span>Server is waking up, this can take up to a minute.</span>
      </div>
    </div>
  );
}
