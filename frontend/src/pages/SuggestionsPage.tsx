import { Fragment, type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import AuthImage from "../components/AuthImage";
import type { Library, SuggestedOutfit, SuggestionResponse, WardrobeItem } from "../api/types";

const PRESETS = ["Casual", "Work", "Formal", "Date night", "Party"];
const ANCHORABLE = new Set(["top", "bottom", "dress", "outerwear", "shoes"]);

function message(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback;
}

export default function SuggestionsPage() {
  const [occasion, setOccasion] = useState("Casual");
  const [anchor, setAnchor] = useState("");
  const [wardrobe, setWardrobe] = useState<WardrobeItem[] | null>(null);
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [suggestions, setSuggestions] = useState<SuggestedOutfit[]>([]);
  const [hints, setHints] = useState<string[]>([]);
  const [hasRun, setHasRun] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const autoRan = useRef(false);

  const load = useCallback(async () => {
    setLoadError("");
    try {
      const [w, l] = await Promise.all([api.get<WardrobeItem[]>("/api/wardrobe/"), api.get<Library[]>("/api/libraries/")]);
      setWardrobe(w);
      setLibraries(l);
    } catch (err) {
      setLoadError(message(err, "Couldn't load your wardrobe."));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const byId = useMemo(() => new Map((wardrobe ?? []).map((w) => [w.id, w])), [wardrobe]);
  const usable = (wardrobe ?? []).filter((i) => i.category !== "unknown").length;
  const anchorOptions = (wardrobe ?? []).filter((i) => ANCHORABLE.has(i.category));

  const generate = useCallback(
    async (opts: { shuffle?: boolean } = {}) => {
      setBusy(true);
      setError("");
      try {
        const res = await api.post<SuggestionResponse>("/api/outfits/suggest", {
          occasion: occasion.trim() || "casual",
          anchor_item_id: anchor ? Number(anchor) : null,
          seed: opts.shuffle ? Math.floor(Math.random() * 1_000_000) : null,
        });
        setSuggestions(res.suggestions);
        setHints(res.hints);
        setHasRun(true);
      } catch (err) {
        setError(message(err, "Could not generate suggestions."));
      } finally {
        setBusy(false);
      }
    },
    [occasion, anchor]
  );

  // Show something useful the moment the page opens instead of an empty form.
  useEffect(() => {
    if (wardrobe && usable >= 2 && !autoRan.current) {
      autoRan.current = true;
      generate();
    }
  }, [wardrobe, usable, generate]);

  async function saveOutfit(s: SuggestedOutfit, libraryId: number | null) {
    await api.post("/api/outfits/", {
      name: s.name.slice(0, 120),
      occasion: occasion.trim().slice(0, 100),
      item_ids: s.item_ids,
      color_harmony: s.color_harmony,
      rationale: s.rationale,
      library_id: libraryId,
    });
    if (libraryId !== null) {
      setLibraries((prev) => prev.map((l) => (l.id === libraryId ? { ...l, outfit_count: l.outfit_count + 1 } : l)));
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    generate();
  }

  return (
    <div className="page">
      <h1>Outfit suggestions</h1>
      <p className="subtitle" style={{ marginBottom: "1.25rem" }}>
        Ranked by color harmony and how well they suit the occasion.
      </p>

      {loadError ? (
        <div className="empty-state">
          <p>{loadError}</p>
          <button onClick={load}>Try again</button>
        </div>
      ) : wardrobe === null ? (
        <div className="skeleton-grid">
          <div className="skeleton-card" />
        </div>
      ) : usable < 2 ? (
        <div className="empty-state">
          <h3>Not enough to work with yet</h3>
          <p>
            Suggestions need at least two items with a category (a top and a bottom, or a dress). You have {wardrobe.length} item
            {wardrobe.length === 1 ? "" : "s"} and {usable} with a category.
          </p>
          <Link to="/wardrobe">
            <button>Go to your wardrobe</button>
          </Link>
        </div>
      ) : (
        <>
          <form className="inline-form" onSubmit={onSubmit}>
            <label className="grow">
              Occasion
              <input value={occasion} maxLength={60} onChange={(e) => setOccasion(e.target.value)} placeholder="casual, work, date night…" />
            </label>
            <label>
              Build around
              <select value={anchor} onChange={(e) => setAnchor(e.target.value)}>
                <option value="">Anything</option>
                {anchorOptions.map((i) => (
                  <option key={i.id} value={i.id}>
                    {(i.description || "Untitled") + ` (${i.category})`}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={busy}>
              {busy ? "Thinking…" : "Suggest outfits"}
            </button>
            <button type="button" className="secondary" disabled={busy || !hasRun} onClick={() => generate({ shuffle: true })}>
              Shuffle
            </button>
            <div className="chip-row full">
              {PRESETS.map((p) => (
                <button
                  key={p}
                  type="button"
                  className={`chip${occasion.toLowerCase() === p.toLowerCase() ? " active" : ""}`}
                  onClick={() => setOccasion(p)}
                >
                  {p}
                </button>
              ))}
            </div>
          </form>

          <div aria-live="polite">
            {error && <div className="form-error">{error}</div>}
            {hints.length > 0 && (
              <div className="form-notice notice-warning">
                <ul className="hint-list">
                  {hints.map((h) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {hasRun && suggestions.length === 0 && !error && (
            <div className="empty-state">
              <p>No outfits matched those constraints. Try a different occasion, or "Anything" for Build around.</p>
            </div>
          )}

          <div className="suggestion-list">
            {suggestions.map((s) => (
              <SuggestionCard key={s.item_ids.join("-")} suggestion={s} byId={byId} libraries={libraries} onSave={saveOutfit} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function SuggestionCard({
  suggestion,
  byId,
  libraries,
  onSave,
}: {
  suggestion: SuggestedOutfit;
  byId: Map<number, WardrobeItem>;
  libraries: Library[];
  onSave: (s: SuggestedOutfit, libraryId: number | null) => Promise<void>;
}) {
  const [libraryId, setLibraryId] = useState("");
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState("");

  async function handleSave() {
    setState("saving");
    setError("");
    try {
      await onSave(suggestion, libraryId ? Number(libraryId) : null);
      setState("saved");
    } catch (err) {
      setError(message(err, "Couldn't save this outfit."));
      setState("idle");
    }
  }

  const items = suggestion.item_ids.map((id) => byId.get(id)).filter((i): i is WardrobeItem => !!i);
  const pct = Math.round(suggestion.match_score * 100);

  return (
    <div className="suggestion-card">
      <div className="suggestion-images">
        {items.map((item, idx) => (
          <Fragment key={item.id}>
            {idx > 0 && <span className="suggestion-join">+</span>}
            <AuthImage src={item.thumb_url} alt={item.description || item.category} className="outfit-thumb" />
          </Fragment>
        ))}
      </div>
      <div className="suggestion-body">
        <div className="suggestion-top-row">
          <h3>{suggestion.name}</h3>
          <span className={`match-badge${pct < 60 ? " low" : ""}`}>{pct}% match</span>
        </div>
        <p className="harmony-tag">{suggestion.color_harmony.replace("_", " ")}</p>
        <p className="suggestion-rationale">{suggestion.rationale}</p>
        {error && <div className="form-error">{error}</div>}
        <div className="row-buttons">
          <select aria-label="Save to library" value={libraryId} onChange={(e) => setLibraryId(e.target.value)} disabled={state === "saved"}>
            <option value="">No library</option>
            {libraries.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
          <button onClick={handleSave} disabled={state !== "idle"}>
            {state === "saving" ? "Saving…" : state === "saved" ? "Saved ✓" : "Save outfit"}
          </button>
          {state === "saved" && (
            <Link to="/library" className="text-link">
              View in Library
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}
