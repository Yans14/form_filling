import type { FieldResult, LayoutTemplateSummary, PlaceholderDefinition, TemplateGroup } from "../lib/types";
import { classNames, statusToneClass, toneDotClass } from "../lib/utils";
import { FieldEditorPanel } from "./field-editor-panel";

function displayValue(field?: FieldResult): string {
  const value = String(field?.value ?? "").trim();
  return value || "No value yet";
}

function isFieldActive(placeholder: PlaceholderDefinition, fieldMap: Map<string, FieldResult>): boolean {
  const dependencies = placeholder.depends_on ?? [];
  if (!dependencies.length) {
    return true;
  }
  return dependencies.every((dependency) => {
    const dependent = fieldMap.get(dependency.field);
    if (!dependent) {
      return false;
    }
    const payload = dependent.value_payload ?? {};
    if (typeof dependency.equals === "boolean") {
      return Boolean((payload as { enabled?: boolean }).enabled) === dependency.equals;
    }
    return String(dependent.value ?? "").trim() === String(dependency.equals).trim();
  });
}

function toneForField(field?: FieldResult): "green" | "yellow" | "red" {
  if (!field || !String(field.value ?? "").trim() || field.status === "missing") {
    return "red";
  }
  if (field.status === "ambiguous" || Number(field.confidence ?? 0) < 80) {
    return "yellow";
  }
  return "green";
}

interface GroupNodeProps {
  group: TemplateGroup;
  template: LayoutTemplateSummary;
  fieldMap: Map<string, FieldResult>;
  selectedKey?: string;
  onSelect: (key: string) => void;
}

function GroupNode({ group, template, fieldMap, selectedKey, onSelect }: GroupNodeProps) {
  const fieldDefinitions = group.field_keys
    .map((key) => template.fields.find((field) => field.key === key))
    .filter((field): field is PlaceholderDefinition => Boolean(field))
    .filter((field) => isFieldActive(field, fieldMap));
  const childGroups = group.child_group_ids
    .map((id) => template.groups.find((candidate) => candidate.id === id))
    .filter((candidate): candidate is TemplateGroup => Boolean(candidate))
    .sort((left, right) => left.order - right.order);

  return (
    <div className="rounded-3xl border border-ink-900/10 bg-paper-50 px-5 py-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="font-semibold text-ink-950">{group.label}</p>
          <p className="mt-1 text-xs uppercase tracking-[0.14em] text-ink-700/60">{group.kind}</p>
        </div>
        <span className="font-mono text-xs text-ink-700/70">{fieldDefinitions.length} active fields</span>
      </div>
      {group.description && <p className="mt-3 text-sm leading-7 text-ink-700">{group.description}</p>}
      {group.clause_preview && (
        <pre className="mt-4 overflow-x-auto rounded-2xl bg-white px-4 py-3 text-xs leading-6 text-ink-800">
          {group.clause_preview}
        </pre>
      )}

      {fieldDefinitions.length > 0 && (
        <div className="mt-4 space-y-2">
          {fieldDefinitions.map((fieldDefinition) => {
            const field = fieldMap.get(fieldDefinition.key);
            const tone = toneForField(field);
            return (
              <button
                type="button"
                key={fieldDefinition.key}
                onClick={() => onSelect(fieldDefinition.key)}
                className={classNames(
                  "flex w-full items-start gap-3 rounded-2xl border px-4 py-3 text-left transition",
                  selectedKey === fieldDefinition.key
                    ? "border-ink-950/15 bg-white"
                    : "border-transparent bg-white/70 hover:border-ink-900/10",
                )}
              >
                <div className="relative mt-1 h-3 w-3 shrink-0">
                  <span className={classNames("absolute inset-0 rounded-full opacity-20", toneDotClass(tone))} />
                  <span className={classNames("absolute inset-[2px] rounded-full", toneDotClass(tone))} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-3">
                    <p className="truncate font-semibold text-ink-950">{fieldDefinition.label}</p>
                    <span className={classNames("rounded-full px-2 py-1 text-[0.65rem] font-semibold", statusToneClass(tone))}>
                      {tone === "green" ? "Resolved" : tone === "yellow" ? "Needs review" : "Missing"}
                    </span>
                  </div>
                  <p className="mt-1 truncate text-sm text-ink-700">{displayValue(field)}</p>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {childGroups.length > 0 && (
        <div className="mt-4 space-y-3 border-l border-ink-900/8 pl-4">
          {childGroups.map((childGroup) => (
            <GroupNode
              key={childGroup.id}
              group={childGroup}
              template={template}
              fieldMap={fieldMap}
              selectedKey={selectedKey}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
}

interface GroupedFieldsPanelProps {
  template: LayoutTemplateSummary;
  fields: FieldResult[];
  selectedKey?: string;
  saving?: boolean;
  onSelect: (key: string) => void;
  onSave: (nextField: FieldResult) => void;
}

export function GroupedFieldsPanel({
  template,
  fields,
  selectedKey,
  saving = false,
  onSelect,
  onSave,
}: GroupedFieldsPanelProps) {
  const fieldMap = new Map(fields.map((field) => [field.key, field]));
  const selectedPlaceholder =
    template.fields.find((placeholder) => placeholder.key === selectedKey) ?? template.fields[0];
  const selectedField = selectedPlaceholder ? fieldMap.get(selectedPlaceholder.key) : undefined;
  const rootGroups = template.groups
    .filter((group) => group.parent_group_id === "group_root" || (!group.parent_group_id && group.id !== "group_root"))
    .sort((left, right) => left.order - right.order);

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
      <div className="space-y-4">
        {rootGroups.map((group) => (
          <GroupNode
            key={group.id}
            group={group}
            template={template}
            fieldMap={fieldMap}
            selectedKey={selectedKey}
            onSelect={onSelect}
          />
        ))}
      </div>
      <FieldEditorPanel placeholder={selectedPlaceholder} field={selectedField} saving={saving} onSave={onSave} />
    </div>
  );
}
