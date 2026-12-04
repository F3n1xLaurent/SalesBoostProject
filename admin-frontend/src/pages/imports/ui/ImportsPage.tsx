import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  analyzeImportSource,
  cancelImportSource,
  createImportSource,
  deleteImportSource,
  fetchImportDetail,
  fetchImportedItems,
  fetchImportedTags,
  fetchImports,
  fetchHoldings,
  generateImportTagRule,
  generateImportTagRules,
  runImportSource,
  updateImportSource,
  type ImportAIConfig,
  type ImportedDataItem,
  type ImportPreviewItem,
  type ImportRunItem,
  type ImportSourceItem,
  type ImportTagOperator,
  type ImportTagRule,
  type HoldingItem,
} from '../../../shared/api/adminPanel';
import { useGlobalHoldingFilter } from '../../../shared/lib/global-holding-filter/useGlobalHoldingFilter';
import { FixedOverlayPortal } from '../../../shared/ui/fixed-overlay-portal/FixedOverlayPortal';
import { HoldingSelectPicker } from '../../../shared/ui/filter-picker/HoldingSelectPicker';
import { FilterPickerField } from '../../../shared/ui/filter-picker/FilterPickerField';
import { FilterPickerMenu } from '../../../shared/ui/filter-picker/FilterPickerMenu';
import { LetsIcon } from '../../../shared/ui/icons/LetsIcon';
import { EditIcon, RefreshIcon, PauseIcon, CloseIcon } from '../../../shared/ui/icons/ActionIcons';
import { DeleteConfirmModal } from '../../../shared/ui/delete-confirm-modal';
import { useToast } from '../../../shared/ui/toast/ToastProvider';

type WizardStep = 1 | 2 | 3;
type DataPageTab = 'data' | 'imports';
type DescriptionModalItem = {
  title: string;
  sourceName: string;
  description: string;
};
type ImportEditModalItem = ImportSourceItem;
type ImportInfoModalData = {
  item: ImportSourceItem;
  runs: ImportRunItem[];
};

const EMPTY_AI_CONFIG: ImportAIConfig = {
  entityType: 'item',
  externalIdField: null,
  titleFields: [],
  descriptionFields: [],
  fieldLabels: {},
  importantFields: [],
  ignoredFields: [],
};

const OPERATORS: { value: ImportTagOperator; label: string }[] = [
  { value: 'equals', label: 'Равно' },
  { value: 'notEquals', label: 'Не равно' },
  { value: 'contains', label: 'Содержит' },
  { value: 'notContains', label: 'Не содержит' },
  { value: 'exists', label: 'Поле заполнено' },
  { value: 'notExists', label: 'Поле пустое' },
  { value: 'greaterThan', label: 'Больше' },
  { value: 'lessThan', label: 'Меньше' },
  { value: 'greaterOrEqual', label: 'Больше или равно' },
  { value: 'lessOrEqual', label: 'Меньше или равно' },
  { value: 'in', label: 'Одно из значений' },
  { value: 'regex', label: 'По шаблону' },
];

const DATA_PAGE_SIZE = 25;

function pluralElements(count: number): string {
  const abs = Math.abs(count) % 100;
  const last = abs % 10;
  if (abs > 10 && abs < 20) return 'элементов';
  if (last === 1) return 'элемент';
  if (last >= 2 && last <= 4) return 'элемента';
  return 'элементов';
}

function filterPickerWidth(labels: string[], min = 120, max = 480): number {
  const longest = labels.reduce((maxLabel, label) => (label.length > maxLabel.length ? label : maxLabel), '');
  const width = Math.ceil(longest.length * 8 + 56);
  return Math.min(Math.max(width, min), max);
}

function overlayCardStyle(width = 920): React.CSSProperties {
  return {
    width: `min(100%, ${width}px)`,
    maxHeight: '90vh',
    overflowY: 'auto',
    background: '#fff',
    borderRadius: 24,
    boxShadow: '0 28px 80px rgba(15,23,42,0.28)',
    padding: 22,
  };
}

function formatDate(value: string | null | undefined): string {
  if (!value) return '—';
  return new Date(value).toLocaleString('ru-RU');
}

function statusLabel(status: ImportSourceItem['status']): string {
  if (status === 'active') return 'Активен';
  if (status === 'paused') return 'Пауза';
  return 'Ошибка';
}

function importStatusBadgeClass(status: ImportSourceItem['status'] | 'running'): string {
  if (status === 'active') return 'sa-status-badge sa-status-norm';
  if (status === 'paused') return 'sa-status-badge sa-status-no-data';
  if (status === 'running') return 'sa-status-badge sa-status-risk';
  return 'sa-status-badge sa-status-critical';
}

function runStatusLabel(status: ImportRunItem['status']): string {
  if (status === 'success') return 'Успешно';
  if (status === 'running') return 'Выполняется';
  return 'Ошибка';
}

function runStatusBadgeClass(status: ImportRunItem['status']): string {
  if (status === 'success') return 'sa-status-badge sa-status-norm';
  if (status === 'running') return 'sa-status-badge sa-status-risk';
  return 'sa-status-badge sa-status-critical';
}

function scheduleLabel(value: string | null | undefined): string {
  if (!value) return 'Вручную';
  if (value === 'hourly') return 'Раз в час';
  if (value === 'daily') return 'Раз в день';
  if (value === 'weekly') return 'Раз в неделю';
  return value;
}

function stringifyRuleValue(value: unknown): string {
  if (value == null) return '';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

function parseRuleValue(value: string): unknown {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  if (trimmed === 'true') return true;
  if (trimmed === 'false') return false;
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed);
  if (trimmed.includes(',')) return trimmed.split(',').map((item) => item.trim()).filter(Boolean);
  return trimmed;
}

function operatorLabel(value: ImportTagOperator): string {
  return OPERATORS.find((operator) => operator.value === value)?.label || value;
}

function flattenFields(value: unknown, prefix = '', out = new Set<string>()): string[] {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    if (prefix) out.add(prefix);
    return Array.from(out);
  }
  for (const [key, nested] of Object.entries(value as Record<string, unknown>)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (nested && typeof nested === 'object' && !Array.isArray(nested)) flattenFields(nested, path, out);
    else out.add(path);
  }
  return Array.from(out);
}

function flattenFieldsFromItems(items: unknown[]): string[] {
  const out = new Set<string>();
  items.forEach((item) => flattenFields(item, '', out));
  return Array.from(out);
}

function compactList(values: string[], fallback = 'Определим автоматически'): string {
  const clean = values.map((value) => value.trim()).filter(Boolean);
  if (clean.length === 0) return fallback;
  return clean.slice(0, 3).join(', ') + (clean.length > 3 ? ` +${clean.length - 3}` : '');
}

function lineClampStyle(lines: number): React.CSSProperties {
  return {
    display: '-webkit-box',
    WebkitBoxOrient: 'vertical',
    WebkitLineClamp: lines,
    overflow: 'hidden',
    whiteSpace: 'pre-line',
  };
}

function CompactTagsCell(props: { tags: string[] }) {
  const [expanded, setExpanded] = useState(false);
  if (props.tags.length === 0) return <span className="sa-meta">—</span>;

  const hiddenCount = Math.max(0, props.tags.length - 2);
  const visibleTags = expanded ? props.tags : props.tags.slice(0, 2);

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 5,
        flexWrap: expanded ? 'wrap' : 'nowrap',
        maxWidth: '100%',
        overflow: expanded ? 'visible' : 'hidden',
      }}
    >
      {visibleTags.map((tag) => (
        <span
          key={tag}
          className="sa-chip"
          title={tag}
          style={{ maxWidth: expanded ? '100%' : 94, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', display: 'inline-block' }}
        >
          {tag}
        </span>
      ))}
      {hiddenCount > 0 && (
        <button
          type="button"
          className="sa-btn-field sa-btn-sm sa-tags-more-btn"
          onClick={(event) => {
            event.stopPropagation();
            setExpanded((current) => !current);
          }}
          title={expanded ? 'Свернуть теги' : props.tags.join(', ')}
          aria-expanded={expanded}
        >
          {expanded ? '−' : `+${hiddenCount}`}
        </button>
      )}
    </div>
  );
}

function MultiSelectFilterPicker(props: {
  options: { value: string; label: string }[];
  selected: string[];
  loading: boolean;
  placeholder: string;
  loadingPlaceholder?: string;
  emptyText?: string;
  disabled?: boolean;
  onChange: (values: string[]) => void;
}) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);
  const normalizedQuery = query.trim().toLowerCase();
  const filteredOptions = props.options
    .filter((option) => !normalizedQuery || option.label.toLowerCase().includes(normalizedQuery))
    .slice(0, 30);

  const pickerWidth = useMemo(
    () => filterPickerWidth([
      props.placeholder,
      props.loadingPlaceholder || '',
      ...props.options.map((option) => option.label),
    ]),
    [props.options, props.placeholder, props.loadingPlaceholder],
  );

  function toggleValue(value: string) {
    if (props.selected.includes(value)) {
      props.onChange(props.selected.filter((item) => item !== value));
      return;
    }
    props.onChange([...props.selected, value]);
  }

  const isDisabled = props.disabled || props.loading || props.options.length === 0;

  return (
    <div
      ref={pickerRef}
      className={`sa-tag-filter-picker${open ? ' sa-tag-filter-picker--open' : ''}`}
      style={{ width: pickerWidth }}
    >
      <FilterPickerField open={open}>
        <input
          className="sa-input"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 160)}
          placeholder={props.loading ? (props.loadingPlaceholder || 'Загрузка...') : props.placeholder}
          disabled={isDisabled}
        />
      </FilterPickerField>
      <FilterPickerMenu open={open && !props.loading}>
        {filteredOptions.length ? filteredOptions.map((option) => {
          const selected = props.selected.includes(option.value);
          return (
            <button
              key={option.value}
              type="button"
              className={`sa-tag-filter-option${selected ? ' sa-tag-filter-option--selected' : ''}`}
              onMouseDown={(event) => { event.preventDefault(); toggleValue(option.value); }}
            >
              <span className="sa-tag-filter-option__label" title={option.label}>{option.label}</span>
              <input type="checkbox" checked={selected} readOnly tabIndex={-1} aria-hidden="true" />
            </button>
          );
        }) : (
          <div className="sa-meta" style={{ padding: 10 }}>{props.emptyText || 'Ничего не найдено'}</div>
        )}
      </FilterPickerMenu>
    </div>
  );
}

function DescriptionModal(props: {
  item: DescriptionModalItem | null;
  onClose: () => void;
}) {
  if (!props.item) return null;
  return (
    <FixedOverlayPortal>
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 130 }}
      onClick={props.onClose}
    >
      <div style={overlayCardStyle(760)} onClick={(event) => event.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', marginBottom: 16 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 22 }}>{props.item.title}</h2>
            <div style={{ marginTop: 6, color: 'var(--sa-text-secondary)', fontSize: 13 }}>{props.item.sourceName}</div>
          </div>
          <button type="button" className="sa-btn-outline sa-btn-icon" onClick={props.onClose} aria-label="Закрыть">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
        <pre
          style={{
            margin: 0,
            whiteSpace: 'pre-wrap',
            fontFamily: 'inherit',
            color: 'var(--sa-text)',
            lineHeight: 1.55,
            fontSize: 14,
          }}
        >
          {props.item.description}
        </pre>
      </div>
    </div>
    </FixedOverlayPortal>
  );
}

function TagRulesEditor(props: {
  availableFields: string[];
  tagRules: ImportTagRule[];
  onChange: (rules: ImportTagRule[]) => void;
}) {
  const [ruleName, setRuleName] = useState('');
  const [ruleField, setRuleField] = useState('');
  const [ruleOperator, setRuleOperator] = useState<ImportTagOperator>('equals');
  const [ruleValue, setRuleValue] = useState('');
  const [aiRuleText, setAiRuleText] = useState('');
  const [manualModalOpen, setManualModalOpen] = useState(false);
  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function updateRule(ruleId: string, patch: Partial<ImportTagRule>) {
    props.onChange(props.tagRules.map((item) => (item.id === ruleId ? { ...item, ...patch } : item)));
  }

  function updateRuleCondition(ruleId: string, patch: Partial<ImportTagRule['condition']>) {
    props.onChange(props.tagRules.map((item) => (
      item.id === ruleId ? { ...item, condition: { ...item.condition, ...patch } } : item
    )));
  }

  function addManualRule() {
    if (!ruleName.trim() || !ruleField.trim()) return;
    props.onChange([
      ...props.tagRules,
      {
        id: `rule-${Date.now()}`,
        name: ruleName.trim(),
        enabled: true,
        condition: { field: ruleField.trim(), operator: ruleOperator, value: parseRuleValue(ruleValue) },
      },
    ]);
    setRuleName('');
    setRuleField('');
    setRuleValue('');
    setRuleOperator('equals');
    setManualModalOpen(false);
  }

  async function addAiRule() {
    setBusy(true);
    setError(null);
    try {
      const generated = await generateImportTagRule({ text: aiRuleText, availableFields: props.availableFields });
      props.onChange([...props.tagRules, { id: `rule-${Date.now()}`, enabled: true, ...generated }]);
      setAiRuleText('');
      setAiModalOpen(false);
    } catch (ruleError) {
      setError(ruleError instanceof Error ? ruleError.message : 'Не удалось сформировать правило.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      {error && <div style={{ padding: 12, borderRadius: 14, background: '#fef2f2', color: '#b91c1c', fontSize: 14 }}>{error}</div>}

      <section style={{ display: 'grid', gap: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <div>
            <h4 style={{ margin: '0 0 4px', fontSize: 16 }}>Правила автотегов</h4>
            <div className="sa-meta">Источник будет сам проставлять эти теги при импорте.</div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <span className="sa-chip">{props.tagRules.length} правил</span>
            <button className="sa-btn-outline sa-btn-sm" onClick={() => { setError(null); setManualModalOpen(true); }}>Добавить вручную</button>
            <button className="sa-btn-primary sa-btn-sm" onClick={() => { setError(null); setAiModalOpen(true); }}>AI-правило</button>
          </div>
        </div>
        {props.tagRules.length ? props.tagRules.map((rule, index) => (
          <div key={rule.id} style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: '8px 10px', display: 'grid', gridTemplateColumns: 'minmax(118px, 1.1fr) minmax(118px, 1fr) minmax(118px, 1fr) minmax(100px, 0.8fr) auto auto', gap: 8, alignItems: 'center', overflowX: 'auto', background: rule.enabled ? '#fff' : '#f9fafb' }}>
            <input className="sa-input" style={{ minHeight: 34, height: 34 }} aria-label={`Тег правила ${index + 1}`} value={rule.name} onChange={(event) => updateRule(rule.id, { name: event.target.value })} />
            <select className="sa-select" style={{ minHeight: 34, height: 34 }} aria-label="Поле" value={rule.condition.field} onChange={(event) => updateRuleCondition(rule.id, { field: event.target.value })}>
              {props.availableFields.includes(rule.condition.field) ? null : <option value={rule.condition.field}>{rule.condition.field}</option>}
              {props.availableFields.map((field) => <option key={field} value={field}>{field}</option>)}
            </select>
            <select className="sa-select" style={{ minHeight: 34, height: 34 }} aria-label="Условие" value={rule.condition.operator} onChange={(event) => updateRuleCondition(rule.id, { operator: event.target.value as ImportTagOperator })}>
              {OPERATORS.map((operator) => <option key={operator.value} value={operator.value}>{operator.label}</option>)}
            </select>
            <input className="sa-input" style={{ minHeight: 34, height: 34 }} aria-label="Значение" placeholder={operatorLabel(rule.condition.operator)} value={stringifyRuleValue(rule.condition.value)} onChange={(event) => updateRuleCondition(rule.id, { value: parseRuleValue(event.target.value) })} />
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--sa-text-secondary)', fontSize: 12, whiteSpace: 'nowrap' }}>
              <input
                type="checkbox"
                checked={rule.enabled}
                onChange={(event) => updateRule(rule.id, { enabled: event.target.checked })}
              />
              Вкл.
            </label>
            <button className="sa-btn-outline sa-btn-sm" onClick={() => props.onChange(props.tagRules.filter((item) => item.id !== rule.id))}>Удалить</button>
          </div>
        )) : (
          <div style={{ padding: 14, border: '1px dashed var(--sa-divider)', borderRadius: 12, color: 'var(--sa-text-secondary)', fontSize: 14 }}>
            Правил пока нет. Добавьте вручную или сформируйте через AI.
          </div>
        )}
      </section>

      {manualModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 140 }} onClick={() => setManualModalOpen(false)}>
          <div style={overlayCardStyle(620)} onClick={(event) => event.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', marginBottom: 16 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 20 }}>Добавить правило</h3>
                <div className="sa-meta" style={{ marginTop: 4 }}>Выберите тег и условие, при котором он ставится.</div>
              </div>
              <button type="button" className="sa-btn-outline sa-btn-icon" onClick={() => setManualModalOpen(false)} aria-label="Закрыть">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
              </button>
            </div>
            <div style={{ display: 'grid', gap: 12 }}>
              <label style={{ display: 'grid', gap: 6 }}>
                <span className="sa-meta">Название тега</span>
                <input className="sa-input" autoFocus placeholder="Например: VIP" value={ruleName} onChange={(event) => setRuleName(event.target.value)} />
              </label>
              <label style={{ display: 'grid', gap: 6 }}>
                <span className="sa-meta">Поле данных</span>
                <select className="sa-select" value={ruleField} onChange={(event) => setRuleField(event.target.value)}>
                  <option value="">Выберите поле</option>
                  {props.availableFields.map((field) => <option key={field} value={field}>{field}</option>)}
                </select>
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <label style={{ display: 'grid', gap: 6 }}>
                  <span className="sa-meta">Условие</span>
                  <select className="sa-select" value={ruleOperator} onChange={(event) => setRuleOperator(event.target.value as ImportTagOperator)}>
                    {OPERATORS.map((operator) => <option key={operator.value} value={operator.value}>{operator.label}</option>)}
                  </select>
                </label>
                <label style={{ display: 'grid', gap: 6 }}>
                  <span className="sa-meta">Значение</span>
                  <input className="sa-input" placeholder="С чем сравнить" value={ruleValue} onChange={(event) => setRuleValue(event.target.value)} />
                </label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button className="sa-btn-outline" onClick={() => setManualModalOpen(false)}>Отмена</button>
                <button className="sa-btn-primary" disabled={!ruleName.trim() || !ruleField.trim()} onClick={addManualRule}>Добавить</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {aiModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 140 }} onClick={() => setAiModalOpen(false)}>
          <div style={overlayCardStyle(620)} onClick={(event) => event.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', marginBottom: 16 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 20 }}>AI-правило</h3>
                <div className="sa-meta" style={{ marginTop: 4 }}>Опишите обычными словами, какой тег и когда ставить.</div>
              </div>
              <button type="button" className="sa-btn-outline sa-btn-icon" onClick={() => setAiModalOpen(false)} aria-label="Закрыть">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
              </button>
            </div>
            <div style={{ display: 'grid', gap: 12 }}>
              <textarea className="sa-input" autoFocus rows={4} value={aiRuleText} onChange={(event) => setAiRuleText(event.target.value)} placeholder="Например: проставь тег Комиссия, если в данных есть комиссия" />
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button className="sa-btn-outline" onClick={() => setAiModalOpen(false)}>Отмена</button>
                <button className="sa-btn-primary" disabled={busy || !aiRuleText.trim()} onClick={() => void addAiRule()}>{busy ? 'Создаем...' : 'Создать правило'}</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function fieldsFromImportSource(item: ImportSourceItem): string[] {
  return Array.from(new Set([
    ...item.aiConfig.importantFields,
    ...item.aiConfig.titleFields,
    ...item.aiConfig.descriptionFields,
    ...Object.keys(item.aiConfig.fieldLabels || {}),
    item.aiConfig.externalIdField || '',
  ].map((field) => field.trim()).filter(Boolean)));
}

function fieldsFromImportedItems(items: ImportedDataItem[]): string[] {
  const out = new Set<string>();
  items.forEach((item) => {
    flattenFields(item.rawData, '', out);
    flattenFields(item.normalizedData, '', out);
  });
  return Array.from(out);
}

function ImportEditModal(props: {
  item: ImportEditModalItem | null;
  onClose: () => void;
  onSaved: (item: ImportSourceItem) => void;
  onDeleted?: (importId: string) => void;
}) {
  const { showToast } = useToast();
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [schedule, setSchedule] = useState('manual');
  const [tagRules, setTagRules] = useState<ImportTagRule[]>([]);
  const [editTab, setEditTab] = useState<'settings' | 'tags'>('settings');
  const [sourceFields, setSourceFields] = useState<string[]>([]);
  const [sourceFieldsLoading, setSourceFieldsLoading] = useState(false);
  const [pendingTemplate, setPendingTemplate] = useState<{ url: string; config: ImportAIConfig; preview: string;
    format: ImportSourceItem['format']; itemsPath: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!props.item) return;
    setName(props.item.name);
    setUrl(props.item.url);
    setSchedule(props.item.schedule || 'manual');
    setTagRules(props.item.tagRules);
    setEditTab('settings');
    setSourceFields(fieldsFromImportSource(props.item));
    setPendingTemplate(null);
    setAttempted(false);
    setDeleteConfirmOpen(false);
    setError(null);
  }, [props.item]);

  useEffect(() => {
    if (!props.item) return;
    let cancelled = false;
    setSourceFieldsLoading(true);
    fetchImportedItems({ sourceId: props.item.id, limit: 100 })
      .then((result) => {
        if (cancelled || !props.item) return;
        setSourceFields(Array.from(new Set([
          ...fieldsFromImportSource(props.item),
          ...fieldsFromImportedItems(result.items),
        ])));
      })
      .catch(() => {
        if (!cancelled && props.item) setSourceFields(fieldsFromImportSource(props.item));
      })
      .finally(() => {
        if (!cancelled) setSourceFieldsLoading(false);
      });
    return () => { cancelled = true; };
  }, [props.item]);

  if (!props.item) return null;

  const nameInvalid = attempted && !name.trim();
  const urlInvalid = attempted && !url.trim();

  async function rebuildTemplate() {
    if (!url.trim()) { setError('Укажите URL источника.'); return; }
    setBusy(true);
    setError(null);
    try {
      const sourceUrl = url.trim();
      const result = await analyzeImportSource(sourceUrl);
      const identityField = props.item?.aiConfig.externalIdField;
      if (identityField && !flattenFieldsFromItems(result.sampleItems).includes(identityField)) {
        throw new Error('В источнике изменилось поле идентификатора. Требуется проверить сопоставление карточек перед обновлением.');
      }
      setPendingTemplate({ url: sourceUrl, config: { ...result.aiConfig,
        externalIdField: identityField || result.aiConfig.externalIdField }, preview: result.previewItems[0]?.description || '',
        format: result.format, itemsPath: result.itemsPath });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Не удалось обновить шаблон описания.');
    } finally { setBusy(false); }
  }

  async function save() {
    if (!props.item) return;
    setAttempted(true);
    if (!name.trim() || !url.trim()) {
      setEditTab('settings');
      setError('Заполните название и URL источника.');
      showToast({ type: 'error', title: 'Не удалось сохранить импорт', description: 'Заполните обязательные поля.' });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await updateImportSource(props.item.id, {
        name: name.trim(),
        url: url.trim(),
        schedule: schedule === 'manual' ? null : schedule,
        tagRules,
        ...(pendingTemplate?.url === url.trim() ? { aiConfig: pendingTemplate.config,
          format: pendingTemplate.format, itemsPath: pendingTemplate.itemsPath } : {}),
      });
      showToast({ type: 'success', title: 'Импорт сохранён', description: updated.name });
      props.onSaved(updated);
      props.onClose();
    } catch (saveError) {
      const message = saveError instanceof Error ? saveError.message : 'Не удалось сохранить импорт.';
      setError(message);
      showToast({ type: 'error', title: 'Не удалось сохранить импорт', description: message });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!props.item) return;
    setBusy(true);
    setError(null);
    try {
      const id = props.item.id;
      const deletedName = props.item.name;
      await deleteImportSource(id);
      showToast({ type: 'success', title: 'Импорт удалён', description: deletedName });
      props.onDeleted?.(id);
      setDeleteConfirmOpen(false);
      props.onClose();
    } catch (deleteError) {
      const message = deleteError instanceof Error ? deleteError.message : 'Не удалось удалить импорт.';
      setError(message);
      showToast({ type: 'error', title: 'Не удалось удалить импорт', description: message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
    <FixedOverlayPortal>
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 130 }}
      onClick={props.onClose}
    >
      <div className="sa-imports-overlay-card" style={{ width: 'min(100%, 980px)' }} onClick={(event) => event.stopPropagation()}>
        <div className="sa-imports-overlay-card__header">
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start' }}>
            <div>
              <h2 style={{ margin: 0, fontSize: 24 }}>Редактировать импорт</h2>
              <div style={{ marginTop: 6, color: 'var(--sa-text-secondary)', fontSize: 13 }}>{props.item.format} · {props.item.itemsPath}</div>
            </div>
            <button type="button" className="sa-btn-brutal-3d sa-modal-close" onClick={props.onClose} aria-label="Закрыть" title="Закрыть">
              <CloseIcon />
            </button>
          </div>
          {error && <div style={{ padding: 12, borderRadius: 14, background: '#fef2f2', color: '#b91c1c', fontSize: 14, marginTop: 14 }}>{error}</div>}
        </div>

        <div className="sa-imports-overlay-card__body">
          <div style={{ display: 'grid', gap: 18 }}>
            <section className="sa-imports-panel">
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10 }}>
                <div><div className="sa-meta">Статус</div><span className={importStatusBadgeClass(props.item.status)}>{statusLabel(props.item.status)}</span></div>
                <div><div className="sa-meta">Запуск</div><strong>{scheduleLabel(schedule === 'manual' ? null : schedule)}</strong></div>
                <div><div className="sa-meta">Формат</div><strong>{props.item.format.toUpperCase()}</strong></div>
                <div><div className="sa-meta">Правил тегов</div><strong>{tagRules.length}</strong></div>
              </div>
              <div>
                <div className="sa-meta">Источник данных</div>
                <div style={{ wordBreak: 'break-all' }}>{url}</div>
              </div>
            </section>

            <div className="sa-dialog-tabs" style={{ marginBottom: 0 }}>
              <button
                type="button"
                className={`sa-dialog-tab ${editTab === 'settings' ? 'sa-dialog-tab-active' : ''}`}
                onClick={() => setEditTab('settings')}
              >
                Настройки
              </button>
              <button
                type="button"
                className={`sa-dialog-tab ${editTab === 'tags' ? 'sa-dialog-tab-active' : ''}`}
                onClick={() => setEditTab('tags')}
              >
                Теги
              </button>
            </div>

            {editTab === 'settings' && (
              <section className="sa-imports-panel">
                <div>
                  <h3 style={{ margin: '0 0 4px', fontSize: 17 }}>Настройки источника</h3>
                  <div className="sa-meta">Здесь меняются название, ссылка и периодичность импорта.</div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
                  <label style={{ display: 'grid', gap: 6 }}>
                    <span>Название</span>
                    <input
                      className={`sa-input${nameInvalid ? ' sa-field-invalid' : ''}`}
                      value={name}
                      onChange={(event) => setName(event.target.value)}
                      aria-invalid={nameInvalid || undefined}
                    />
                  </label>
                  <label style={{ display: 'grid', gap: 6 }}>
                    <span>URL источника</span>
                    <input
                      className={`sa-input${urlInvalid ? ' sa-field-invalid' : ''}`}
                      value={url}
                      onChange={(event) => { setUrl(event.target.value); setPendingTemplate(null); }}
                      disabled={busy}
                      aria-invalid={urlInvalid || undefined}
                    />
                  </label>
                  <label style={{ display: 'grid', gap: 6 }}>
                    <span>Периодичность запуска</span>
                    <select className="sa-select" value={schedule} onChange={(event) => setSchedule(event.target.value)}>
                      <option value="manual">Вручную</option>
                      <option value="hourly">Раз в час</option>
                      <option value="daily">Раз в день</option>
                      <option value="weekly">Раз в неделю</option>
                    </select>
                  </label>
                </div>
                <div style={{ display: 'grid', gap: 8 }}>
                  <button type="button" className="sa-btn-outline" disabled={busy || !url.trim()} onClick={() => void rebuildTemplate()}>
                    Обновить шаблон описания
                  </button>
                  <div className="sa-meta">Выберем важные данные на одном примере и применим шаблон ко всем записям.</div>
                  {pendingTemplate && <>
                    <div style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>{pendingTemplate.preview}</div>
                    <div className="sa-meta">Сохраните изменения и запустите импорт, чтобы обновить описания.</div>
                  </>}
                </div>
              </section>
            )}

            {editTab === 'tags' && (
              <section className="sa-imports-panel">
                <div>
                  <h3 style={{ margin: '0 0 4px', fontSize: 17 }}>Правила тегов</h3>
                  <div className="sa-meta">
                    Теги автоматически проставляются новым данным при запуске этого импорта.
                    {sourceFieldsLoading ? ' Загружаем поля из данных...' : ` Доступно полей: ${sourceFields.length}.`}
                  </div>
                </div>
                <TagRulesEditor availableFields={sourceFields} tagRules={tagRules} onChange={setTagRules} />
              </section>
            )}
          </div>
        </div>

        <div className="sa-imports-overlay-card__footer">
          <div className="sa-modal-footer-row">
            <button type="button" className="sa-btn-danger" disabled={busy} onClick={() => setDeleteConfirmOpen(true)}>
              Удалить импорт
            </button>
            <div className="sa-modal-footer-row__right">
              <button type="button" className="sa-btn-outline" onClick={props.onClose} disabled={busy}>Отмена</button>
              <button type="button" className="sa-btn-primary" disabled={busy || !name.trim() || !url.trim()} onClick={() => void save()}>
                {busy ? 'Сохраняем...' : 'Сохранить'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
    </FixedOverlayPortal>
    <DeleteConfirmModal
      open={deleteConfirmOpen}
      title="Удалить импорт?"
      saving={busy}
      onCancel={() => setDeleteConfirmOpen(false)}
      onConfirm={() => { void remove(); }}
    />
    </>
  );
}

function ImportInfoModal(props: {
  data: ImportInfoModalData | null;
  onClose: () => void;
}) {
  if (!props.data) return null;
  const { item, runs } = props.data;
  const latestRuns = runs.slice(0, 5);

  return (
    <FixedOverlayPortal>
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 130 }}
      onClick={props.onClose}
    >
      <div style={overlayCardStyle(860)} onClick={(event) => event.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', marginBottom: 18 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 24 }}>{item.name}</h2>
            <div style={{ marginTop: 6, color: 'var(--sa-text-secondary)', fontSize: 13 }}>Информация об импорте</div>
          </div>
          <button type="button" className="sa-btn-brutal-3d sa-modal-close" onClick={props.onClose} aria-label="Закрыть" title="Закрыть">
            <CloseIcon />
          </button>
        </div>

        <div style={{ display: 'grid', gap: 16 }}>
          <section className="sa-imports-panel">
            <h3 style={{ margin: 0, fontSize: 16 }}>Основное</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
              <div><div className="sa-meta">Статус</div><span className={importStatusBadgeClass(item.status)}>{statusLabel(item.status)}</span></div>
              <div><div className="sa-meta">Запуск</div><strong>{scheduleLabel(item.schedule)}</strong></div>
              <div><div className="sa-meta">Формат</div><strong>{item.format.toUpperCase()}</strong></div>
              <div><div className="sa-meta">Загружено данных</div><strong>{item.itemsCount}</strong></div>
              <div><div className="sa-meta">Последний запуск</div><strong>{formatDate(item.lastRunAt)}</strong></div>
            </div>
            <div>
              <div className="sa-meta">Источник</div>
              <div style={{ wordBreak: 'break-all' }}>{item.url}</div>
            </div>
            {item.lastError && (
              <div style={{ padding: 12, borderRadius: 14, background: '#fef2f2', color: '#b91c1c', fontSize: 14 }}>
                Последняя ошибка: {item.lastError}
              </div>
            )}
          </section>

          <section className="sa-imports-panel">
            <h3 style={{ margin: 0, fontSize: 16 }}>Теги</h3>
            {item.tagRules.length ? (
              <div style={{ display: 'grid', gap: 8 }}>
                {item.tagRules.map((rule) => (
                  <div key={rule.id} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', padding: '8px 0', borderBottom: '1px solid var(--sa-divider)' }}>
                    <div>
                      <strong>{rule.name}</strong>
                      <div className="sa-meta">{rule.condition.field} {rule.condition.operator} {stringifyRuleValue(rule.condition.value)}</div>
                    </div>
                    <span className="sa-chip">{rule.enabled ? 'Включен' : 'Выключен'}</span>
                  </div>
                ))}
              </div>
            ) : <div className="sa-meta">Правила тегов пока не настроены.</div>}
          </section>

          <section className="sa-imports-panel">
            <h3 style={{ margin: 0, fontSize: 16 }}>Последние 5 запусков</h3>
            {latestRuns.length ? (
              <div className="sa-table-wrap">
                <table className="sa-table">
                  <thead>
                    <tr>
                      <th>Дата</th>
                      <th>Статус</th>
                      <th className="sa-text-right">Найдено</th>
                      <th className="sa-text-right">Новых</th>
                      <th className="sa-text-right">Обновлено</th>
                    </tr>
                  </thead>
                  <tbody>
                    {latestRuns.map((run) => (
                      <tr key={run.id}>
                        <td>{formatDate(run.startedAt)}</td>
                        <td><span className={runStatusBadgeClass(run.status)}>{runStatusLabel(run.status)}</span></td>
                        <td className="sa-text-right">{run.totalItems}</td>
                        <td className="sa-text-right">{run.createdItems}</td>
                        <td className="sa-text-right">{run.updatedItems}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="sa-meta">Запусков пока не было.</div>}
          </section>
        </div>
      </div>
    </div>
    </FixedOverlayPortal>
  );
}

function ImportWizard(props: {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  holdings: HoldingItem[];
  selectedHoldingId: string | null;
}) {
  const [step, setStep] = useState<WizardStep>(1);
  const [holdingId, setHoldingId] = useState('');
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [schedule, setSchedule] = useState('manual');
  const [format, setFormat] = useState<ImportSourceItem['format']>('json');
  const [itemsPath, setItemsPath] = useState('');
  const [sampleItems, setSampleItems] = useState<unknown[]>([]);
  const [aiConfig, setAiConfig] = useState<ImportAIConfig>(EMPTY_AI_CONFIG);
  const [previewItems, setPreviewItems] = useState<ImportPreviewItem[]>([]);
  const [tagRules, setTagRules] = useState<ImportTagRule[]>([]);
  const [autoRulesGenerated, setAutoRulesGenerated] = useState(false);
  const [autoRulesBusy, setAutoRulesBusy] = useState(false);
  const [autoRulesError, setAutoRulesError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const availableFields = useMemo(() => flattenFieldsFromItems(sampleItems), [sampleItems]);

  useEffect(() => {
    if (!props.open) return;
    setStep(1);
    setHoldingId(props.selectedHoldingId || props.holdings[0]?.id || '');
    setName('');
    setUrl('');
    setSchedule('manual');
    setFormat('json');
    setItemsPath('');
    setSampleItems([]);
    setAiConfig(EMPTY_AI_CONFIG);
    setPreviewItems([]);
    setTagRules([]);
    setAutoRulesGenerated(false);
    setAutoRulesBusy(false);
    setAutoRulesError(null);
    setAttempted(false);
    setError(null);
  }, [props.open, props.selectedHoldingId, props.holdings]);

  if (!props.open) return null;

  const nameInvalid = attempted && !name.trim();
  const holdingInvalid = attempted && !holdingId;
  const urlInvalid = attempted && !url.trim();

  async function generateAutoRules(sample: unknown[], fields: string[]) {
    if (sample.length === 0 || fields.length === 0) return;
    setAutoRulesBusy(true);
    setAutoRulesError(null);
    try {
      const generatedRules = await generateImportTagRules({ sampleItems: sample.slice(0, 1), availableFields: fields });
      setTagRules(generatedRules);
      setAutoRulesGenerated(true);
    } catch (rulesError) {
      setAutoRulesError(rulesError instanceof Error ? rulesError.message : 'Не удалось сформировать автотеги.');
      setAutoRulesGenerated(true);
    } finally {
      setAutoRulesBusy(false);
    }
  }

  async function analyze() {
    setAttempted(true);
    setError(null);
    setAutoRulesError(null);
    if (!name.trim() || !holdingId || !url.trim()) {
      setError('Заполните обязательные поля.');
      return;
    }
    setBusy(true);
    try {
      const result = await analyzeImportSource(url);
      setFormat(result.format);
      setItemsPath(result.itemsPath);
      setSampleItems(result.sampleItems);
      setAiConfig(result.aiConfig);
      setPreviewItems(result.previewItems);
      setTagRules([]);
      setAutoRulesGenerated(false);
      setStep(2);
    } catch (analyzeError) {
      setError(analyzeError instanceof Error ? analyzeError.message : 'Не удалось проанализировать источник.');
    } finally {
      setBusy(false);
    }
  }

  async function openTagStep() {
    setStep(3);
  }

  async function saveImport() {
    setBusy(true);
    setError(null);
    try {
      await createImportSource({
        holdingId,
        name: name.trim(),
        url,
        format,
        schedule: schedule === 'manual' ? null : schedule,
        itemsPath,
        aiConfig,
        tagRules,
      });
      props.onSaved();
      props.onClose();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'Не удалось сохранить импорт.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <FixedOverlayPortal>
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.48)', display: 'grid', placeItems: 'center', padding: 20, zIndex: 120 }}
      onClick={props.onClose}
    >
      <div style={overlayCardStyle()} onClick={(event) => event.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', marginBottom: 18 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 24 }}>Создать импорт</h2>
            <div style={{ marginTop: 6, color: 'var(--sa-text-secondary)', fontSize: 13 }}>Шаг {step} из 3</div>
          </div>
          <button type="button" className="sa-btn-brutal-3d sa-modal-close" onClick={props.onClose} aria-label="Закрыть" title="Закрыть">
            <CloseIcon />
          </button>
        </div>

        {error && <div style={{ padding: 12, borderRadius: 14, background: '#fef2f2', color: '#b91c1c', fontSize: 14, marginBottom: 14 }}>{error}</div>}

        {step === 1 && (
          <form onSubmit={(event) => { event.preventDefault(); void analyze(); }} style={{ display: 'grid', gap: 14 }}>
            <label style={{ display: 'grid', gap: 6 }}>
              <span>Название</span>
              <input
                className={`sa-input${nameInvalid ? ' sa-field-invalid' : ''}`}
                value={name}
                onChange={(event) => setName(event.target.value)}
                aria-invalid={nameInvalid || undefined}
              />
            </label>
            <label style={{ display: 'grid', gap: 6 }}>
              <span>Компания</span>
              <select
                className={`sa-select${holdingInvalid ? ' sa-field-invalid' : ''}`}
                value={holdingId}
                onChange={(event) => setHoldingId(event.target.value)}
                aria-invalid={holdingInvalid || undefined}
              >
                <option value="">Выберите компанию</option>
                {props.holdings.map((holding) => <option key={holding.id} value={holding.id}>{holding.name}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 6 }}>
              <span>URL источника</span>
              <input
                className={`sa-input${urlInvalid ? ' sa-field-invalid' : ''}`}
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://example.com/feed.xml"
                aria-invalid={urlInvalid || undefined}
              />
            </label>
            <label style={{ display: 'grid', gap: 6 }}>
              <span>Периодичность</span>
              <select className="sa-select" value={schedule} onChange={(event) => setSchedule(event.target.value)}>
                <option value="manual">Вручную</option>
                <option value="hourly">Раз в час</option>
                <option value="daily">Раз в день</option>
                <option value="weekly">Раз в неделю</option>
              </select>
            </label>
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="submit" className="sa-btn-primary" disabled={busy || !name.trim() || !holdingId || !url.trim()}>
                {busy ? 'Анализируем...' : 'Проанализировать источник'}
              </button>
            </div>
          </form>
        )}

        {step === 2 && (
          <div style={{ display: 'grid', gap: 14 }}>
            <div style={{ display: 'grid', gap: 6 }}>
              <h3 style={{ margin: 0, fontSize: 18 }}>Источник распознан</h3>
              <div className="sa-meta">Проверили структуру данных и подготовили понятный вид для импорта.</div>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10 }}>
              <div style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: 12, background: '#fff' }}>
                <div className="sa-meta">Нашли примеров</div>
                <strong style={{ display: 'block', marginTop: 4, fontSize: 20 }}>{sampleItems.length}</strong>
              </div>
              <div style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: 12, background: '#fff' }}>
                <div className="sa-meta">Название элемента</div>
                <strong style={{ display: 'block', marginTop: 4, fontSize: 14, ...lineClampStyle(1) }}>{compactList(aiConfig.titleFields)}</strong>
              </div>
              <div style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: 12, background: '#fff' }}>
                <div className="sa-meta">Описание собираем из</div>
                <strong style={{ display: 'block', marginTop: 4, fontSize: 14, ...lineClampStyle(1) }}>{compactList(aiConfig.descriptionFields, 'ключевых полей')}</strong>
              </div>
              <div style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: 12, background: '#fff' }}>
                <div className="sa-meta">Автотеги</div>
                <strong style={{ display: 'block', marginTop: 4, fontSize: 14, ...lineClampStyle(1) }}>
                  {autoRulesBusy ? 'Готовим...' : tagRules.length ? `Готово: ${tagRules.length}` : autoRulesGenerated ? 'Не сформированы' : 'Настроить на следующем шаге'}
                </strong>
              </div>
            </div>
            {autoRulesError && (
              <div style={{ padding: 10, borderRadius: 12, background: '#fff7ed', color: '#9a3412', fontSize: 13, display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                <span>Автотеги не сформировались автоматически. Их можно добавить на следующем шаге.</span>
                <button
                  type="button"
                  className="sa-btn-outline sa-btn-sm"
                  disabled={autoRulesBusy || sampleItems.length === 0 || availableFields.length === 0}
                  onClick={() => void generateAutoRules(sampleItems, availableFields)}
                >
                  {autoRulesBusy ? 'Пробуем...' : 'Попробовать снова'}
                </button>
              </div>
            )}
            <div style={{ display: 'grid', gap: 8 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center' }}>
                <strong style={{ fontSize: 15 }}>Примеры данных</strong>
                <span className="sa-chip">{format.toUpperCase()}</span>
              </div>
              {previewItems.slice(0, 3).map((item, index) => (
                <div key={index} style={{ border: '1px solid var(--sa-divider)', borderRadius: 12, padding: '10px 12px', background: '#fff', display: 'grid', gap: 4 }}>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <span className="sa-chip">#{index + 1}</span>
                    <strong style={{ ...lineClampStyle(1) }}>{item.title}</strong>
                  </div>
                  <div style={{ color: 'var(--sa-text-secondary)', fontSize: 13, ...lineClampStyle(2) }}>{item.description}</div>
                </div>
              ))}
              {previewItems.length > 3 && <div className="sa-meta">Еще {previewItems.length - 3} примера скрыты, чтобы не перегружать окно.</div>}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}>
              <button className="sa-btn-outline" onClick={() => setStep(1)}>Назад</button>
              <button className="sa-btn-primary" disabled={busy} onClick={() => void openTagStep()}>
                {autoRulesBusy ? 'Теги готовятся...' : 'Настроить теги'}
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div style={{ display: 'grid', gap: 16 }}>
            <button type="button" className="sa-btn-outline" disabled={autoRulesBusy}
              onClick={() => void generateAutoRules(sampleItems, availableFields)}>
              {autoRulesBusy ? 'Готовим правила...' : 'Предложить правила тегов'}
            </button>
            {autoRulesError && <div role="alert" className="sa-meta">{autoRulesError}</div>}
            <TagRulesEditor availableFields={availableFields} tagRules={tagRules} onChange={setTagRules} />
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}>
              <button className="sa-btn-outline" onClick={() => setStep(2)}>Назад</button>
              <button className="sa-btn-primary" disabled={busy || !name.trim() || !holdingId || !url.trim()} onClick={() => void saveImport()}>{busy ? 'Сохраняем...' : 'Сохранить импорт'}</button>
            </div>
          </div>
        )}
      </div>
    </div>
    </FixedOverlayPortal>
  );
}

export function ImportsPage() {
  const { showToast } = useToast();
  const [activePageTab, setActivePageTab] = useState<DataPageTab>('data');
  const [holdings, setHoldings] = useState<HoldingItem[]>([]);
  const [holdingsLoading, setHoldingsLoading] = useState(true);
  const [selectedHoldingId, setSelectedHoldingId] = useGlobalHoldingFilter(holdings, !holdingsLoading);
  const [items, setItems] = useState<ImportSourceItem[]>([]);
  const [dataItems, setDataItems] = useState<ImportedDataItem[]>([]);
  const [dataTotal, setDataTotal] = useState(0);
  const [dataPage, setDataPage] = useState(0);
  const [availableTags, setAvailableTags] = useState<string[]>([]);
  const [search, setSearch] = useState('');
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [selectedImportIds, setSelectedImportIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [dataLoading, setDataLoading] = useState(true);
  const [filtersLoading, setFiltersLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [runningImportId, setRunningImportId] = useState<string | null>(null);
  const runControllersRef = useRef(new Map<string, AbortController>());
  const [wizardOpen, setWizardOpen] = useState(false);
  const [editModalItem, setEditModalItem] = useState<ImportEditModalItem | null>(null);
  const [infoModalData, setInfoModalData] = useState<ImportInfoModalData | null>(null);
  const [descriptionModalItem, setDescriptionModalItem] = useState<DescriptionModalItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dataError, setDataError] = useState<string | null>(null);

  async function loadHoldings() {
    setHoldingsLoading(true);
    try {
      const next = await fetchHoldings({ status: 'active' });
      setHoldings(next);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Не удалось загрузить компании.');
    } finally {
      setHoldingsLoading(false);
    }
  }

  async function loadList() {
    if (!selectedHoldingId) {
      setItems([]);
      setSelectedImportIds([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const next = await fetchImports({ holdingId: selectedHoldingId });
      setItems(next);
      setSelectedImportIds((current) => current.filter((id) => next.some((item) => item.id === id)));
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Не удалось загрузить импорты.');
    } finally {
      setLoading(false);
    }
  }

  async function loadDataItems() {
    if (!selectedHoldingId) {
      setDataItems([]);
      setDataTotal(0);
      setDataLoading(false);
      return;
    }
    setDataLoading(true);
    setDataError(null);
    try {
      const result = await fetchImportedItems({
        limit: DATA_PAGE_SIZE,
        offset: dataPage * DATA_PAGE_SIZE,
        holdingId: selectedHoldingId,
        search,
        tags: selectedTags,
        sourceIds: selectedImportIds,
      });
      setDataItems(result.items);
      setDataTotal(result.total);
    } catch (loadError) {
      setDataError(loadError instanceof Error ? loadError.message : 'Не удалось загрузить данные.');
    } finally {
      setDataLoading(false);
    }
  }

  async function loadTags() {
    if (!selectedHoldingId) {
      setAvailableTags([]);
      setSelectedTags([]);
      setFiltersLoading(false);
      return;
    }
    setFiltersLoading(true);
    try {
      const tags = await fetchImportedTags({ holdingId: selectedHoldingId });
      setAvailableTags(tags);
      setSelectedTags((current) => current.filter((tag) => tags.includes(tag)));
    } finally {
      setFiltersLoading(false);
    }
  }

  useEffect(() => { void loadHoldings(); }, []);
  useEffect(() => {
    void loadList();
    void loadTags();
  }, [selectedHoldingId]);
  useEffect(() => { void loadDataItems(); }, [selectedHoldingId, search, selectedTags, selectedImportIds, dataPage]);
  useEffect(() => {
    const maxPage = Math.max(0, Math.ceil(dataTotal / DATA_PAGE_SIZE) - 1);
    if (dataPage > maxPage) setDataPage(maxPage);
  }, [dataTotal, dataPage]);

  async function runImport(id: string) {
    setBusyId(id);
    setRunningImportId(id);
    const controller = new AbortController();
    runControllersRef.current.set(id, controller);
    try {
      await runImportSource(id, { signal: controller.signal });
      await loadList();
      await loadDataItems();
      await loadTags();
      showToast({ type: 'success', title: 'Данные обновлены' });
    } catch (runError) {
      if (runError instanceof DOMException && runError.name === 'AbortError') return;
      const message = runError instanceof Error ? runError.message : 'Не удалось обновить данные.';
      setError(message);
      showToast({ type: 'error', title: 'Не удалось обновить', description: message });
    } finally {
      runControllersRef.current.delete(id);
      setBusyId((current) => (current === id ? null : current));
      setRunningImportId((current) => (current === id ? null : current));
    }
  }

  async function stopImportLoading(item: ImportSourceItem) {
    runControllersRef.current.get(item.id)?.abort();
    runControllersRef.current.delete(item.id);
    setRunningImportId((current) => (current === item.id ? null : current));
    setBusyId((current) => (current === item.id ? null : current));
    try {
      await cancelImportSource(item.id);
      await loadList();
      showToast({ type: 'success', title: 'Загрузка остановлена' });
    } catch (stopError) {
      const message = stopError instanceof Error ? stopError.message : 'Не удалось остановить загрузку.';
      setError(message);
      showToast({ type: 'error', title: 'Не удалось остановить загрузку', description: message });
    }
  }

  function handleImportSaved(item: ImportSourceItem) {
    setItems((current) => current.map((entry) => (entry.id === item.id ? item : entry)));
    void loadList();
    void loadTags();
  }

  function handleImportDeleted(importId: string) {
    setItems((current) => current.filter((entry) => entry.id !== importId));
    setSelectedImportIds((current) => current.filter((id) => id !== importId));
    void loadList();
    void loadDataItems();
    void loadTags();
  }

  async function openImportInfo(item: ImportSourceItem) {
    setBusyId(item.id);
    try {
      const detail = await fetchImportDetail(item.id);
      setInfoModalData({ item: detail.item, runs: detail.runs });
    } catch (detailError) {
      const message = detailError instanceof Error ? detailError.message : 'Не удалось загрузить информацию об импорте.';
      setError(message);
      showToast({ type: 'error', title: 'Не удалось открыть импорт', description: message });
    } finally {
      setBusyId(null);
    }
  }

  const dataTotalPages = Math.max(1, Math.ceil(dataTotal / DATA_PAGE_SIZE));
  const dataPageStart = dataTotal === 0 ? 0 : dataPage * DATA_PAGE_SIZE + 1;
  const dataPageEnd = Math.min(dataTotal, dataPage * DATA_PAGE_SIZE + dataItems.length);
  const activeImportId = runningImportId ?? items.find((item) => item.activeRun?.status === 'running')?.id ?? null;

  useEffect(() => {
    if (!activeImportId) return;
    const timer = window.setInterval(() => {
      void loadList();
      void loadDataItems();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [activeImportId, selectedHoldingId, search, selectedTags, selectedImportIds, dataPage]);

  function openDescriptionItem(item: ImportedDataItem) {
    setDescriptionModalItem({
      title: item.title,
      sourceName: item.importSourceName,
      description: item.description,
    });
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap', marginBottom: 12 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
          <h1 className="sa-page-title" style={{ marginBottom: 0 }}>Данные</h1>
          {activePageTab === 'data' && (
            <span className="sa-meta" style={{ fontSize: 14 }}>
              {dataTotal.toLocaleString('ru-RU')} {pluralElements(dataTotal)}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          <HoldingSelectPicker
            holdings={holdings}
            value={selectedHoldingId}
            onChange={(holdingId) => {
              setSelectedHoldingId(holdingId);
              setSelectedTags([]);
              setSelectedImportIds([]);
              setDataPage(0);
            }}
            disabled={holdingsLoading || holdings.length === 0}
            loading={holdingsLoading}
          />
          {activePageTab === 'imports' && (
            <button type="button" className="sa-btn-brutal-3d" disabled={holdings.length === 0} onClick={() => setWizardOpen(true)}>
              <LetsIcon name="add-light" size={16} bold />
              Создать импорт
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="sa-batch-live-error" style={{ marginBottom: 12 }}>{error}</div>
      )}
      {dataError && activePageTab === 'data' && (
        <div className="sa-batch-live-error" style={{ marginBottom: 12 }}>{dataError}</div>
      )}

      <div className="sa-dialog-tabs" style={{ marginBottom: 16 }}>
        <button
          type="button"
          className={`sa-dialog-tab ${activePageTab === 'data' ? 'sa-dialog-tab-active' : ''}`}
          onClick={() => setActivePageTab('data')}
        >
          Данные
        </button>
        <button
          type="button"
          className={`sa-dialog-tab ${activePageTab === 'imports' ? 'sa-dialog-tab-active' : ''}`}
          onClick={() => setActivePageTab('imports')}
        >
          Импорт
        </button>
      </div>

      {activePageTab === 'data' && (
        <>
          <div className="sa-toolbar sa-toolbar-split sa-holdings-toolbar" style={{ marginBottom: 16 }}>
            <div className="sa-toolbar-filters" style={{ flex: 1 }}>
              <div className="sa-search-wrap">
                <svg className="sa-search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="11" cy="11" r="8" /><path d="M21 21l-4.35-4.35" />
                </svg>
                <input
                  className="sa-search-input"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setDataPage(0);
                  }}
                  placeholder="Поиск по названию, описанию или данным"
                />
              </div>
              <div className="sa-tag-filter-picker-wrap">
                <MultiSelectFilterPicker
                  options={availableTags.map((tag) => ({ value: tag, label: tag }))}
                  selected={selectedTags}
                  loading={filtersLoading}
                  placeholder="Теги"
                  loadingPlaceholder="Загружаем теги..."
                  emptyText="Теги не найдены"
                  onChange={(tags) => {
                    setSelectedTags(tags);
                    setDataPage(0);
                  }}
                />
              </div>
              <div className="sa-tag-filter-picker-wrap">
                <MultiSelectFilterPicker
                  options={items.map((item) => ({ value: item.id, label: item.name }))}
                  selected={selectedImportIds}
                  loading={loading}
                  placeholder="Импорт"
                  loadingPlaceholder="Загружаем импорты..."
                  emptyText="Импорты не найдены"
                  onChange={(importIds) => {
                    setSelectedImportIds(importIds);
                    setDataPage(0);
                  }}
                />
              </div>
            </div>
          </div>

          {(selectedTags.length > 0 || selectedImportIds.length > 0) && (
            <div className="sa-tag-filter-chips">
              {selectedTags.map((tag) => (
                <button
                  key={`tag-${tag}`}
                  type="button"
                  className="sa-chip sa-tag-filter-chip"
                  onClick={() => {
                    setSelectedTags((current) => current.filter((item) => item !== tag));
                    setDataPage(0);
                  }}
                  title={`Убрать фильтр: ${tag}`}
                >
                  <span className="sa-tag-filter-chip__label">{tag}</span>
                  <span className="sa-tag-filter-chip__remove" aria-hidden="true">×</span>
                </button>
              ))}
              {selectedImportIds.map((importId) => {
                const importItem = items.find((item) => item.id === importId);
                const label = importItem?.name || 'Импорт';
                return (
                  <button
                    key={`import-${importId}`}
                    type="button"
                    className="sa-chip sa-tag-filter-chip"
                    onClick={() => {
                      setSelectedImportIds((current) => current.filter((item) => item !== importId));
                      setDataPage(0);
                    }}
                    title={`Убрать фильтр: ${label}`}
                  >
                    <span className="sa-tag-filter-chip__label">{label}</span>
                    <span className="sa-tag-filter-chip__remove" aria-hidden="true">×</span>
                  </button>
                );
              })}
              <button
                type="button"
                className="sa-chip sa-tag-filter-chip-reset"
                onClick={() => {
                  setSelectedTags([]);
                  setSelectedImportIds([]);
                  setDataPage(0);
                }}
              >
                Сбросить всё
              </button>
            </div>
          )}

          <div className="sa-companies-table-wrap sa-holdings-table-wrap">
            <table className="sa-table sa-holdings-table sa-imports-data-table">
              <colgroup>
                <col className="sa-col-name" />
                <col className="sa-col-desc" />
                <col className="sa-col-source" />
                <col className="sa-col-tags" />
                <col className="sa-col-updated" />
              </colgroup>
              <thead>
                <tr>
                  <th>Название</th>
                  <th>Описание</th>
                  <th>Источник</th>
                  <th>Теги</th>
                  <th>Обновлено</th>
                </tr>
              </thead>
              <tbody>
                {dataLoading ? (
                  <tr><td colSpan={5} className="sa-meta" style={{ padding: 28 }}>Загрузка...</td></tr>
                ) : dataItems.length === 0 ? (
                  <tr><td colSpan={5} className="sa-meta" style={{ padding: 28 }}>Данных пока нет</td></tr>
                ) : dataItems.map((item) => (
                  <tr
                    key={item.id}
                    className="sa-row-clickable"
                    onClick={() => openDescriptionItem(item)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(event) => event.key === 'Enter' && openDescriptionItem(item)}
                  >
                    <td title={item.title}>
                      <div className="sa-cell-name sa-imports-title">{item.title}</div>
                    </td>
                    <td>
                      <div className="sa-imports-desc" style={{ color: 'var(--sa-text-secondary)' }}>{item.description}</div>
                    </td>
                    <td title={item.importSourceName}>
                      <div className="sa-imports-source">{item.importSourceName}</div>
                    </td>
                    <td onClick={(event) => event.stopPropagation()}>
                      <CompactTagsCell tags={item.tags} />
                    </td>
                    <td>{formatDate(item.updatedAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', flexWrap: 'wrap', marginTop: 16 }}>
            <div className="sa-meta">
              Показано {dataPageStart}-{dataPageEnd} из {dataTotal}
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="sa-btn-field sa-btn-sm"
                disabled={dataLoading || dataPage === 0}
                onClick={() => setDataPage((current) => Math.max(0, current - 1))}
              >
                Назад
              </button>
              <span className="sa-chip">Страница {dataPage + 1} из {dataTotalPages}</span>
              <button
                type="button"
                className="sa-btn-field sa-btn-sm"
                disabled={dataLoading || dataPage + 1 >= dataTotalPages}
                onClick={() => setDataPage((current) => current + 1)}
              >
                Вперед
              </button>
            </div>
          </div>
        </>
      )}

      {activePageTab === 'imports' && (
        <div className="sa-companies-table-wrap sa-holdings-table-wrap">
          <table className="sa-table sa-holdings-table sa-imports-sources-table">
              <colgroup>
                <col className="sa-col-name" />
                <col className="sa-col-status" />
                <col className="sa-col-url" />
                <col className="sa-col-format" />
                <col className="sa-col-updated" />
                <col className="sa-col-num" />
                <col className="sa-col-actions" />
              </colgroup>
              <thead>
                <tr>
                  <th>Название</th>
                  <th>Статус</th>
                  <th>URL</th>
                  <th>Формат</th>
                  <th>Последний запуск</th>
                  <th className="sa-text-right">Элементы</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={7} className="sa-meta" style={{ padding: 28 }}>Загрузка...</td></tr>
                ) : items.length === 0 ? (
                  <tr><td colSpan={7} className="sa-meta" style={{ padding: 28 }}>Импортов пока нет</td></tr>
                ) : items.map((item) => {
                  const isRunningImport = activeImportId === item.id;
                  const isAnyImportRunning = activeImportId !== null;
                  return (
                  <tr
                    key={item.id}
                    className="sa-row-clickable"
                    onClick={() => { void openImportInfo(item); }}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(event) => event.key === 'Enter' && void openImportInfo(item)}
                  >
                    <td title={item.name}>
                      <div style={{ display: 'grid', gap: 4 }}>
                        <div className="sa-cell-name sa-imports-title">{item.name}</div>
                        {isRunningImport && (
                          <span className="sa-ai-summary-loading" style={{ fontSize: 12 }}>
                            <span className="sa-ai-summary-spinner" aria-hidden="true" />
                            Идёт загрузка данных...
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      {isRunningImport ? (
                        <span className={importStatusBadgeClass('running')}>Загружается</span>
                      ) : (
                        <span className={importStatusBadgeClass(item.status)}>{statusLabel(item.status)}</span>
                      )}
                    </td>
                    <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.url}</td>
                    <td>{item.format}</td>
                    <td>{formatDate(item.lastRunAt)}</td>
                    <td className="sa-text-right">{item.itemsCount}</td>
                    <td className="sa-holdings-actions-cell" onClick={(event) => event.stopPropagation()}>
                      <div>
                        {isRunningImport ? (
                          <button
                            type="button"
                            className="sa-btn-outline sa-btn-sm sa-imports-run-btn"
                            onClick={() => void stopImportLoading(item)}
                          >
                            <PauseIcon />
                            Остановить
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="sa-btn-outline sa-btn-sm sa-imports-run-btn"
                            disabled={busyId === item.id || isAnyImportRunning}
                            onClick={() => void runImport(item.id)}
                          >
                            <RefreshIcon />
                            Обновить
                          </button>
                        )}
                        <button
                          type="button"
                          className="sa-btn-icon sa-btn-brutal-3d-icon"
                          disabled={busyId === item.id}
                          onClick={() => setEditModalItem(item)}
                          aria-label="Редактировать импорт"
                          title="Редактировать"
                        >
                          <EditIcon />
                        </button>
                      </div>
                    </td>
                  </tr>
                );})}
              </tbody>
            </table>
        </div>
      )}

      <ImportWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onSaved={() => { void loadList(); void loadDataItems(); void loadTags(); showToast({ type: 'success', title: 'Импорт создан' }); }}
        holdings={holdings}
        selectedHoldingId={selectedHoldingId || null}
      />
      <ImportInfoModal data={infoModalData} onClose={() => setInfoModalData(null)} />
      <ImportEditModal
        item={editModalItem}
        onClose={() => setEditModalItem(null)}
        onSaved={handleImportSaved}
        onDeleted={handleImportDeleted}
      />
      <DescriptionModal item={descriptionModalItem} onClose={() => setDescriptionModalItem(null)} />
    </div>
  );
}
