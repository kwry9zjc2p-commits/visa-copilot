"use client";

import { FormEvent, useState } from "react";
import { useLocale } from "../context/LocaleContext";
import {
  DOSSIER_KINDS, DOSSIER_STATUSES, FIELD_KEYS, INCOTERMS,
  type DossierFields, type DossierItem, type DossierKind, type DossierStatus, type FieldKey, type LinkedDocument,
} from "../lib/dossiers";
import { errorKeyForResult, reasonKey } from "../lib/errors";
import { Icon } from "./ui";

export type ItemDraft = { product: string; quantity: string; unit: string; unit_price: string };
export type DossierFormValues = {
  kind: DossierKind;
  status: DossierStatus;
  fields: Record<FieldKey, string>;
  items: ItemDraft[];
  document_sources: Partial<Record<FieldKey, string>>;
};
export type FormError = { status: number; code?: string; field?: string; reason?: string };

export function initialValues(fields?: DossierFields, items?: DossierItem[], kind: DossierKind = "order", status: DossierStatus = "to_complete"): DossierFormValues {
  const values = {} as Record<FieldKey, string>;
  for (const key of FIELD_KEYS) values[key] = fields?.[key] ?? "";
  return {
    kind,
    status,
    fields: values,
    items: (items ?? []).map((item) => ({ product: item.product, quantity: item.quantity ?? "", unit: item.unit ?? "", unit_price: item.unit_price ?? "" })),
    document_sources: {},
  };
}

/** Only changed fields are sent, so untouched values keep their provenance ("analysed text", "document"). */
export function changedFields(values: DossierFormValues, original?: DossierFields): Partial<Record<FieldKey, string>> {
  const out: Partial<Record<FieldKey, string>> = {};
  for (const key of FIELD_KEYS) {
    const before = original?.[key] ?? "";
    if (values.fields[key].trim() !== before || values.document_sources[key]) out[key] = values.fields[key];
  }
  return out;
}

export function itemsChanged(values: DossierFormValues, original: DossierItem[]): boolean {
  const before = initialValues(undefined, original).items;
  return JSON.stringify(before) !== JSON.stringify(values.items.map((i) => ({ ...i, product: i.product.trim() })));
}

const DATE_FIELDS: FieldKey[] = ["order_date", "requested_date"];
const LONG_FIELDS: FieldKey[] = ["notes", "payment_terms"];
const MAX_LENGTH: Partial<Record<FieldKey, number>> = {
  reference: 100, client_name: 200, client_contact: 200, destination: 200, incoterm_place: 200, currency: 3, total_amount: 32, payment_terms: 300, notes: 5000,
};

export function DossierForm({
  initial, documents = [], submitLabel, busyLabel, onSubmit, onCancel, error,
}: {
  initial: DossierFormValues;
  documents?: LinkedDocument[];
  submitLabel: string;
  busyLabel: string;
  onSubmit: (values: DossierFormValues) => Promise<void>;
  onCancel?: () => void;
  error: FormError | null;
}) {
  const { t } = useLocale();
  const [values, setValues] = useState<DossierFormValues>(initial);
  const [busy, setBusy] = useState(false);

  function setField(key: FieldKey, value: string) {
    setValues((v) => ({ ...v, fields: { ...v.fields, [key]: value } }));
  }
  function setItem(index: number, patch: Partial<ItemDraft>) {
    setValues((v) => ({ ...v, items: v.items.map((item, i) => (i === index ? { ...item, ...patch } : item)) }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      await onSubmit({ ...values, items: values.items.filter((i) => i.product.trim() || i.quantity.trim() || i.unit.trim() || i.unit_price.trim()) });
    } finally {
      setBusy(false);
    }
  }

  const errorField = error?.field ?? "";
  const errorText = error ? (reasonKey(error.reason) ? t(reasonKey(error.reason)!) : t(errorKeyForResult(error))) : "";
  const fieldError = (key: string) => (errorField === key || errorField.startsWith(`${key}.`) ? errorText : "");
  const described = (key: string, hint?: boolean) => [hint ? `${key}-hint` : "", fieldError(key) ? `${key}-error` : ""].filter(Boolean).join(" ") || undefined;

  return (
    <form onSubmit={submit} noValidate className="space-y-6">
      {error && !FIELD_KEYS.includes(errorField as FieldKey) && !errorField.startsWith("items") && (
        <p role="alert" className="alert-error text-sm">{errorText}</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="f-kind" className="field-label">{t("dossiers.field.kind")}</label>
          <select id="f-kind" className="input" value={values.kind} onChange={(e) => setValues((v) => ({ ...v, kind: e.target.value as DossierKind }))}>
            {DOSSIER_KINDS.map((k) => <option key={k} value={k}>{t(`dossiers.kind.${k}`)}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-status" className="field-label">{t("dossiers.field.status")}</label>
          <select id="f-status" className="input" value={values.status} onChange={(e) => setValues((v) => ({ ...v, status: e.target.value as DossierStatus }))}>
            {DOSSIER_STATUSES.map((s) => <option key={s} value={s}>{t(`dossiers.status.${s}`)}</option>)}
          </select>
        </div>
        {FIELD_KEYS.map((key) => {
          const id = `f-${key}`;
          const hint = key === "currency" ? t("dossiers.field.currency.hint") : key === "total_amount" ? t("dossiers.field.amount.hint") : key === "client_contact" ? t("dossiers.field.contact.hint") : "";
          const message = fieldError(key);
          const common = {
            id,
            "aria-invalid": Boolean(message),
            "aria-describedby": described(id, Boolean(hint)),
            value: values.fields[key],
          };
          return (
            <div key={key} className={LONG_FIELDS.includes(key) ? "sm:col-span-2" : ""}>
              <label htmlFor={id} className="field-label">
                {t(`dossiers.field.${key}`)} <span className="font-normal text-slate-600">({t("common.optional")})</span>
              </label>
              {key === "incoterm" ? (
                <select {...common} className="input" onChange={(e) => setField(key, e.target.value)}>
                  <option value="">{t("dossiers.field.incoterm.none")}</option>
                  {INCOTERMS.map((code) => <option key={code} value={code}>{code}</option>)}
                </select>
              ) : LONG_FIELDS.includes(key) ? (
                <textarea {...common} rows={key === "notes" ? 4 : 2} dir="auto" maxLength={MAX_LENGTH[key]} className="input" onChange={(e) => setField(key, e.target.value)} />
              ) : (
                <input
                  {...common}
                  className="input"
                  dir={key === "client_contact" || key === "currency" || key === "total_amount" ? "ltr" : "auto"}
                  type={DATE_FIELDS.includes(key) ? "date" : "text"}
                  inputMode={key === "total_amount" ? "decimal" : undefined}
                  autoCapitalize={key === "currency" ? "characters" : undefined}
                  maxLength={MAX_LENGTH[key]}
                  onChange={(e) => setField(key, e.target.value)}
                />
              )}
              {hint && <p id={`${id}-hint`} className="field-hint">{hint}</p>}
              {documents.length > 0 && values.fields[key].trim() && !DATE_FIELDS.includes(key) && key !== "notes" && (
                <div className="mt-1.5">
                  <label htmlFor={`${id}-src`} className="text-xs font-medium text-slate-600">{t("dossiers.source.fromDocument")}</label>
                  <select id={`${id}-src`} className="input mt-1 min-h-9 py-1 text-sm" value={values.document_sources[key] ?? ""} onChange={(e) => setValues((v) => ({ ...v, document_sources: { ...v.document_sources, [key]: e.target.value || undefined } }))}>
                    <option value="">{t("dossiers.source.fromDocument.none")}</option>
                    {documents.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
                  </select>
                </div>
              )}
              {message && <p id={`${id}-error`} role="alert" className="field-error">{message}</p>}
            </div>
          );
        })}
      </div>

      <fieldset className="space-y-3">
        <legend className="text-base font-semibold text-slate-950">{t("dossiers.items.title")} <span className="text-sm font-normal text-slate-600">({t("common.optional")})</span></legend>
        {fieldError("items") && <p role="alert" className="field-error">{fieldError("items")}</p>}
        {values.items.length === 0 && <p className="text-sm text-slate-600">{t("dossiers.items.empty")}</p>}
        {values.items.map((item, index) => (
          <div key={index} className="grid gap-2 rounded-xl border border-slate-200 p-3 sm:grid-cols-[2fr_1fr_1fr_1fr_auto] sm:items-end">
            {([["product", "dossiers.items.product"], ["quantity", "dossiers.items.quantity"], ["unit", "dossiers.items.unit"], ["unit_price", "dossiers.items.unitPrice"]] as const).map(([name, label]) => (
              <div key={name}>
                <label htmlFor={`item-${index}-${name}`} className="text-xs font-semibold text-slate-700">{t(label)}</label>
                <input
                  id={`item-${index}-${name}`}
                  className="input mt-1"
                  dir={name === "product" || name === "unit" ? "auto" : "ltr"}
                  inputMode={name === "quantity" || name === "unit_price" ? "decimal" : undefined}
                  maxLength={name === "product" ? 200 : 32}
                  value={item[name]}
                  aria-invalid={Boolean(fieldError(`items.${index}`))}
                  onChange={(e) => setItem(index, { [name]: e.target.value })}
                />
              </div>
            ))}
            <button type="button" className="btn-ghost-danger" aria-label={t("dossiers.items.remove", { index: index + 1 })} onClick={() => setValues((v) => ({ ...v, items: v.items.filter((_, i) => i !== index) }))}>
              <Icon name="trash" />
            </button>
          </div>
        ))}
        {values.items.length < 100 && (
          <button type="button" className="btn-secondary" onClick={() => setValues((v) => ({ ...v, items: [...v.items, { product: "", quantity: "", unit: "", unit_price: "" }] }))}>
            <Icon name="plus" />{t("dossiers.items.add")}
          </button>
        )}
      </fieldset>

      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} aria-busy={busy} className="btn-primary">{busy ? busyLabel : submitLabel}</button>
        {onCancel && <button type="button" className="btn-secondary" onClick={onCancel} disabled={busy}>{t("dossiers.info.cancel")}</button>}
      </div>
    </form>
  );
}

export function itemsPayload(items: ItemDraft[]) {
  return items.map((i) => ({ product: i.product, quantity: i.quantity || null, unit: i.unit || null, unit_price: i.unit_price || null }));
}
