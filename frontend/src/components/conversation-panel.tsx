import { formatDateTime } from "../lib/utils";
import type { MatterHistoryItem } from "../lib/types";

export function ConversationPanel({ history }: { history: MatterHistoryItem[] }) {
  if (!history.length) {
    return (
      <div className="panel-card flex h-full items-center justify-center px-8 py-12 text-center text-ink-700">
        No conversation history is available for this matter yet.
      </div>
    );
  }

  return (
    <div className="panel-card h-full overflow-y-auto px-6 py-6">
      <div className="space-y-5">
        {history.map((item) => {
          const isUser = item.role === "user";
          return (
            <div key={item.id} className={isUser ? "flex justify-end" : "flex justify-start"}>
              <div className={isUser ? "max-w-3xl" : "max-w-4xl"}>
                <div className={isUser ? "mb-2 flex justify-end" : "mb-2 flex justify-start"}>
                  <span className="font-mono text-[0.68rem] uppercase tracking-[0.16em] text-ink-700/60">
                    {item.kind.replace(/_/g, " ")} · {formatDateTime(item.created_at)}
                  </span>
                </div>
                <div
                  className={
                    isUser
                      ? "rounded-[24px] rounded-tr-md bg-ink-950 px-5 py-4 text-paper-50 shadow-card"
                      : "rounded-[24px] rounded-tl-md border border-ink-900/10 bg-white px-5 py-4 text-ink-900 shadow-card"
                  }
                >
                  <p className="text-sm font-semibold">{item.title}</p>
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-7 opacity-90">{item.body_markdown || "No details."}</p>
                  {item.payload && Object.keys(item.payload).length > 0 && (
                    <details className="mt-4 rounded-2xl border border-white/10 bg-black/5 px-4 py-3 text-xs">
                      <summary className="cursor-pointer font-mono uppercase tracking-[0.14em]">Structured payload</summary>
                      <pre className="mt-3 overflow-x-auto whitespace-pre-wrap font-mono text-[0.72rem] leading-6">
                        {JSON.stringify(item.payload, null, 2)}
                      </pre>
                    </details>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
