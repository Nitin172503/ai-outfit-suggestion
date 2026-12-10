import { type ChangeEvent, type DragEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../api/client";
import AuthImage from "../components/AuthImage";
import { prepareUpload } from "../utils/prepareUpload";
import type { Category, Pattern, WardrobeItem, WardrobeUploadResult } from "../api/types";

const CATEGORIES: Category[] = ["unknown", "top", "bottom", "dress", "outerwear", "shoes", "accessory", "bag"];
const PATTERNS: Pattern[] = ["solid", "striped", "plaid", "floral", "graphic", "textured", "other"];
const ACCEPT = ".jpg,.jpeg,.png,.webp,.zip";

type Filter = "all" | Category;

function message(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback;
}

export default function WardrobePage() {
  const [items, setItems] = useState<WardrobeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [skipped, setSkipped] = useState<string[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [dragging, setDragging] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      setItems(await api.get<WardrobeItem[]>("/api/wardrobe/"));
    } catch (err) {
      setLoadError(message(err, "Couldn't load your wardrobe."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function uploadFiles(files: File[]) {
    if (!files.length || uploading) return;
    setUploading(true);
    setError("");
    setNotice("");
    setSkipped([]);
    let added = 0;
    const skippedAll: string[] = [];
    const failures: string[] = [];
    for (const file of files) {
      try {
        const form = new FormData();
        form.append("file", await prepareUpload(file));
        const result = await api.upload<WardrobeUploadResult>("/api/wardrobe/upload", form);
        added += result.created.length;
        skippedAll.push(...result.skipped);
        setItems((prev) => [...result.created, ...prev]);
      } catch (err) {
        const reason = err instanceof Error ? err.message : "upload failed";
        failures.push(`${file.name}: ${reason}`);
      }
    }
    setUploading(false);
    if (added) setNotice(`Added ${added} item${added === 1 ? "" : "s"}. Pick a category on each card so it can be used in outfits.`);
    if (failures.length) setError(failures.join(" · "));
    setSkipped(skippedAll);
  }

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    uploadFiles(files);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    uploadFiles(Array.from(e.dataTransfer.files));
  }

  async function updateItem(id: number, patch: Partial<Pick<WardrobeItem, "category" | "primary_color" | "pattern" | "description">>) {
    setError("");
    try {
      const updated = await api.patch<WardrobeItem>(`/api/wardrobe/${id}`, patch);
      setItems((prev) => prev.map((i) => (i.id === id ? updated : i)));
    } catch (err) {
      setError(message(err, "Couldn't save that change."));
      throw err;
    }
  }

  async function deleteItem(id: number) {
    setError("");
    try {
      await api.delete(`/api/wardrobe/${id}`);
      setItems((prev) => prev.filter((i) => i.id !== id));
    } catch (err) {
      setError(message(err, "Couldn't delete that item."));
    }
  }

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const i of items) c[i.category] = (c[i.category] ?? 0) + 1;
    return c;
  }, [items]);

  const unclassified = counts["unknown"] ?? 0;
  const visible = filter === "all" ? items : items.filter((i) => i.category === filter);

  return (
    <div
      className={`page${dragging ? " dragging" : ""}`}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) {
          e.preventDefault();
          setDragging(true);
        }
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragging(false);
      }}
      onDrop={onDrop}
    >
      <div className="page-header">
        <div>
          <h1>Wardrobe</h1>
          {!loading && !loadError && (
            <p className="subtitle">
              {items.length} item{items.length === 1 ? "" : "s"} catalogued
            </p>
          )}
        </div>
        <label className="upload-button">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M12 4v12m0-12 5 5m-5-5-5 5M5 19h14" />
          </svg>
          {uploading ? "Uploading…" : "Upload photos or .zip"}
          <input type="file" accept={ACCEPT} multiple onChange={onFileChange} disabled={uploading} hidden />
        </label>
      </div>

      <div aria-live="polite">
        {notice && <div className="form-notice">{notice}</div>}
        {error && <div className="form-error">{error}</div>}
        {skipped.length > 0 && (
          <div className="form-notice notice-warning">
            Skipped {skipped.length} file{skipped.length === 1 ? "" : "s"} that weren't usable images:{" "}
            {skipped.slice(0, 5).join(", ")}
            {skipped.length > 5 ? ` and ${skipped.length - 5} more` : ""}.
          </div>
        )}
      </div>

      {!loading && !loadError && unclassified > 0 && (
        <div className="form-notice notice-warning">
          {unclassified} item{unclassified === 1 ? "" : "s"} still need{unclassified === 1 ? "s" : ""} a category before they
          show up in suggestions — pick one from the dropdown on each card.
        </div>
      )}

      {!loading && !loadError && items.length > 0 && (
        <div className="chip-row" role="tablist" aria-label="Filter by category">
          <Chip active={filter === "all"} onClick={() => setFilter("all")} label={`All (${items.length})`} />
          {unclassified > 0 && (
            <Chip active={filter === "unknown"} onClick={() => setFilter("unknown")} label={`Needs category (${unclassified})`} warn />
          )}
          {CATEGORIES.filter((c) => c !== "unknown" && counts[c]).map((c) => (
            <Chip key={c} active={filter === c} onClick={() => setFilter(c)} label={`${c} (${counts[c]})`} />
          ))}
        </div>
      )}

      {loading ? (
        <div className="skeleton-grid">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="skeleton-card" />
          ))}
        </div>
      ) : loadError ? (
        <div className="empty-state">
          <p>{loadError}</p>
          <button onClick={refresh}>Try again</button>
        </div>
      ) : items.length === 0 ? (
        <div className="empty-state">
          <h3>Your wardrobe is empty</h3>
          <p>
            Drag photos here, or use the upload button. A .zip of many photos works too. Photos of a single garment on a
            plain background give the best color detection.
          </p>
        </div>
      ) : (
        <div className="grid">
          {visible.map((item) => (
            <WardrobeCard
              key={item.id}
              item={item}
              onUpdate={(patch) => updateItem(item.id, patch)}
              onDelete={() => deleteItem(item.id)}
            />
          ))}
        </div>
      )}
      {dragging && <div className="drop-overlay">Drop photos to add them to your wardrobe</div>}
    </div>
  );
}

function Chip({ active, onClick, label, warn }: { active: boolean; onClick: () => void; label: string; warn?: boolean }) {
  return (
    <button type="button" role="tab" aria-selected={active} className={`chip${active ? " active" : ""}${warn ? " warn" : ""}`} onClick={onClick}>
      {label}
    </button>
  );
}

function WardrobeCard({
  item,
  onUpdate,
  onDelete,
}: {
  item: WardrobeItem;
  onUpdate: (patch: Partial<Pick<WardrobeItem, "category" | "primary_color" | "pattern" | "description">>) => Promise<void>;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [color, setColor] = useState(item.primary_color || "#808080");
  const [pattern, setPattern] = useState<Pattern>(item.pattern);
  const [description, setDescription] = useState(item.description);
  const [saving, setSaving] = useState(false);

  async function saveDetails() {
    setSaving(true);
    try {
      await onUpdate({ primary_color: color, pattern, description });
      setEditing(false);
    } catch {
      // the page shows the error; keep the form open so nothing typed is lost
    } finally {
      setSaving(false);
    }
  }

  const label = item.description || `${item.category} item`;

  return (
    <div className="card">
      <div className="card-image">
        {item.primary_color && <span className="card-accent" style={{ background: item.primary_color }} />}
        <AuthImage src={item.thumb_url} alt={label} />
      </div>
      <div className="card-body">
        <div className="card-title-row">
          <select
            aria-label={`Category for ${label}`}
            className={`category-select${item.category === "unknown" ? " unclassified" : ""}`}
            value={item.category}
            onChange={(e) => onUpdate({ category: e.target.value as Category }).catch(() => {})}
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c === "unknown" ? "Set category…" : c}
              </option>
            ))}
          </select>
          {item.primary_color && (
            <span className="swatch" style={{ background: item.primary_color }} title={item.primary_color} />
          )}
        </div>

        {editing ? (
          <div className="edit-form">
            <div className="color-row">
              <input type="color" aria-label="Main color" value={color} onChange={(e) => setColor(e.target.value)} />
              <span>{color}</span>
            </div>
            <select aria-label="Pattern" value={pattern} onChange={(e) => setPattern(e.target.value as Pattern)}>
              {PATTERNS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Short description"
              maxLength={300}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <div className="row-buttons">
              <button onClick={saveDetails} disabled={saving}>
                {saving ? "Saving…" : "Save"}
              </button>
              <button className="secondary" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </div>
          </div>
        ) : confirming ? (
          <div className="edit-form">
            <p className="card-desc">Delete this item? Saved outfits that use it will lose it.</p>
            <div className="row-buttons">
              <button className="danger solid" onClick={onDelete}>
                Yes, delete
              </button>
              <button className="secondary" onClick={() => setConfirming(false)}>
                Keep
              </button>
            </div>
          </div>
        ) : (
          <>
            <p className="card-desc">{item.description || "No description yet"}</p>
            <div className="row-buttons">
              <button className="secondary" onClick={() => setEditing(true)}>
                Edit details
              </button>
              <button className="danger" onClick={() => setConfirming(true)}>
                Delete
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
