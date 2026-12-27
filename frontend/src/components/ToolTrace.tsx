"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight, Wrench, CheckCircle2, AlertTriangle } from "lucide-react";
import type { ToolTraceItem } from "@/lib/types";

export function ToolTrace({ traces }: { traces: ToolTraceItem[] }) {
  const [expanded, setExpanded] = useState(false);
  if (!traces || traces.length === 0) return null;

  return (
    <div className="mt-2 rounded-xl border border-slate-200 bg-slate-50/90 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-3 py-2 text-left font-medium text-slate-700 hover:bg-slate-100/80"
      >
        <span className="flex items-center gap-1.5">
          <Wrench className="h-3.5 w-3.5 text-orange-600" aria-hidden="true" />
          MCP Tool Trace ({traces.length} {traces.length === 1 ? "call" : "calls"})
          <span className="ml-1 flex flex-wrap gap-1">
            {traces.map((t, idx) => {
              const hasErr = Boolean(t.result && "error" in t.result);
              return (
                <span
                  key={`${t.tool}-${idx}`}
                  className={`inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 font-mono text-[11px] ${
                    hasErr ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  {hasErr ? (
                    <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="h-2.5 w-2.5" aria-hidden="true" />
                  )}
                  {t.tool}
                </span>
              );
            })}
          </span>
        </span>
        {expanded ? (
          <ChevronDown className="h-4 w-4 text-slate-400" aria-hidden="true" />
        ) : (
          <ChevronRight className="h-4 w-4 text-slate-400" aria-hidden="true" />
        )}
      </button>

      {expanded && (
        <div className="space-y-2 border-t border-slate-200 p-3">
          {traces.map((tc, i) => (
            <div key={`${tc.tool}-${i}`} className="rounded-lg border border-slate-200 bg-white p-2.5">
              <div className="font-mono font-semibold text-slate-800">
                {i + 1}. {tc.tool}({JSON.stringify(tc.arguments)})
              </div>
              {tc.result && (
                <pre className="mt-1.5 max-h-40 overflow-auto rounded bg-slate-900 p-2 text-[11px] text-slate-100">
                  {JSON.stringify(tc.result, null, 2)}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
