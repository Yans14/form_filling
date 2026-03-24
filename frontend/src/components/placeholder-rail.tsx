import { buildChecklistCounts, classNames, resolvedProgress, statusToneClass, toneDotClass } from "../lib/utils";
import type { PlaceholderChecklistItem } from "../lib/utils";

export type PlaceholderFilter = "all" | "yellow" | "red" | "green";

interface PlaceholderRailProps {
  items: PlaceholderChecklistItem[];
  filter: PlaceholderFilter;
  onFilterChange: (filter: PlaceholderFilter) => void;
  selectedKey?: string;
  onSelect: (key: string) => void;
}

export function PlaceholderRail({
  items,
  filter,
  onFilterChange,
  selectedKey,
  onSelect,
}: PlaceholderRailProps) {
  const counts = buildChecklistCounts(items);
  const progress = resolvedProgress(items);
  const filteredItems =
    filter === "all" ? items : items.filter((item) => item.tone === filter);

  const tabs: Array<{ value: PlaceholderFilter; label: string; count: number }> = [
    { value: "all", label: "All", count: items.length },
    { value: "yellow", label: "Needs review", count: counts.yellow },
    { value: "red", label: "Missing", count: counts.red },
    { value: "green", label: "Resolved", count: counts.green },
  ];

  return (
    <aside className="panel-card flex h-full flex-col overflow-hidden">
      <div className="border-b border-ink-900/8 px-5 py-5">
        <p className="section-label">Placeholder Control</p>
        <div className="mt-2 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-ink-950">Draft readiness</h2>
          <span className="font-mono text-xs text-ink-700">{progress}%</span>
        </div>
        <div className="mt-3 h-2 rounded-full bg-paper-100">
          <div
            className="h-full rounded-full bg-gradient-to-r from-seal-500 to-ink-900 transition-all"
            style={{ width: `${progress}%` }}
          />
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {tabs.map((tab) => (
            <button
              type="button"
              key={tab.value}
              onClick={() => onFilterChange(tab.value)}
              className={classNames(
                "rounded-full px-3 py-1.5 text-xs font-medium transition",
                filter === tab.value
                  ? "bg-ink-950 text-white"
                  : "bg-paper-50 text-ink-700 hover:bg-paper-100",
              )}
            >
              {tab.label} <span className="font-mono opacity-75">{tab.count}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 space-y-2 overflow-y-auto px-3 py-3">
        {filteredItems.map((item) => (
          <button
            type="button"
            key={item.key}
            onClick={() => onSelect(item.key)}
            className={classNames(
              "flex w-full items-start gap-3 rounded-2xl border px-3 py-3 text-left transition",
              selectedKey === item.key
                ? "border-ink-950/15 bg-ink-900/[0.03]"
                : "border-transparent bg-transparent hover:border-ink-900/10 hover:bg-white/60",
            )}
          >
            <div className="relative mt-1 h-3 w-3 shrink-0">
              <span className={classNames("absolute inset-0 rounded-full opacity-20", toneDotClass(item.tone))} />
              <span className={classNames("absolute inset-[2px] rounded-full", toneDotClass(item.tone))} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-3">
                <p className="truncate font-mono text-[0.72rem] uppercase tracking-[0.14em] text-ink-800">
                  {item.label}
                </p>
                <span className={classNames("rounded-full px-2 py-1 text-[0.65rem] font-semibold", statusToneClass(item.tone))}>
                  {item.toneLabel}
                </span>
              </div>
              <p className={classNames("mt-1 truncate text-sm", item.tone === "green" ? "text-success-600" : item.tone === "yellow" ? "text-warning-600" : "text-danger-600")}>
                {item.valuePreview}
              </p>
              <p className="mt-1 font-mono text-[0.72rem] text-ink-700/70">Confidence {item.confidence}%</p>
            </div>
          </button>
        ))}
        {!filteredItems.length && (
          <div className="rounded-2xl border border-dashed border-ink-900/10 bg-paper-50 px-4 py-5 text-sm text-ink-700">
            No placeholders match the current filter.
          </div>
        )}
      </div>
    </aside>
  );
}
