import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import AuthImage from "../components/AuthImage";
import type { Library, Outfit } from "../api/types";

function message(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback;
}

export default function LibraryPage() {
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [outfits, setOutfits] = useState<Outfit[] | null>(null);
  const [newName, setNewName] = useState("");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [confirmLibrary, setConfirmLibrary] = useState<number | null>(null);
  const [confirmOutfit, setConfirmOutfit] = useState<number | null>(null);

  const refreshLibraries = useCallback(async () => {
    try {
      setLibraries(await api.get<Library[]>("/api/libraries/"));
    } catch (err) {
      setLoadError(message(err, "Couldn't load your libraries."));
    }
  }, []);

  const loadOutfits = useCallback(async () => {
    setOutfits(null);
    setLoadError("");
    try {
      const path = selected === null ? "/api/outfits/" : `/api/outfits/?library_id=${selected}`;
      setOutfits(await api.get<Outfit[]>(path));
    } catch (err) {
      setLoadError(message(err, "Couldn't load your outfits."));
      setOutfits([]);
    }
  }, [selected]);

  useEffect(() => {
    refreshLibraries();
  }, [refreshLibraries]);

  useEffect(() => {
    loadOutfits();
  }, [loadOutfits]);

  async function createLibrary(e: FormEvent) {
    e.preventDefault();
    if (!newName.trim()) return;
    setError("");
    try {
      await api.post<Library>("/api/libraries/", { name: newName });
      setNewName("");
      await refreshLibraries();
    } catch (err) {
      setError(message(err, "Could not create library"));
    }
  }

  async function deleteLibrary(id: number) {
    setError("");
    try {
      await api.delete(`/api/libraries/${id}`);
      setConfirmLibrary(null);
      if (selected === id) setSelected(null);
      else await loadOutfits();
      await refreshLibraries();
    } catch (err) {
      setError(message(err, "Could not delete library"));
    }
  }

  async function moveOutfit(outfit: Outfit, libraryId: number | null) {
    setError("");
    try {
      await api.patch(`/api/outfits/${outfit.id}`, { library_id: libraryId });
      await Promise.all([loadOutfits(), refreshLibraries()]);
    } catch (err) {
      setError(message(err, "Could not move outfit"));
    }
  }

  async function deleteOutfit(id: number) {
    setError("");
    try {
      await api.delete(`/api/outfits/${id}`);
      setConfirmOutfit(null);
      setOutfits((prev) => (prev ?? []).filter((o) => o.id !== id));
      await refreshLibraries();
    } catch (err) {
      setError(message(err, "Could not delete outfit"));
    }
  }

  const title = selected === null ? "All saved outfits" : libraries.find((l) => l.id === selected)?.name ?? "Library";

  return (
    <div className="page library-page">
      <aside className="library-sidebar">
        <h2>Libraries</h2>
        <ul className="library-list">
          <li className={selected === null ? "active" : ""}>
            <button className="list-button" onClick={() => setSelected(null)}>
              All outfits
            </button>
          </li>
          {libraries.map((lib) => (
            <li key={lib.id} className={selected === lib.id ? "active" : ""}>
              {confirmLibrary === lib.id ? (
                <span className="confirm-inline">
                  Delete?{" "}
                  <button className="link-danger" onClick={() => deleteLibrary(lib.id)}>
                    Yes
                  </button>
                  <button className="list-button" onClick={() => setConfirmLibrary(null)}>
                    No
                  </button>
                </span>
              ) : (
                <>
                  <button className="list-button grow" onClick={() => setSelected(lib.id)}>
                    {lib.name} <em>({lib.outfit_count})</em>
                  </button>
                  <button className="link-danger" aria-label={`Delete library ${lib.name}`} onClick={() => setConfirmLibrary(lib.id)}>
                    ×
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
        <form className="library-add-form" onSubmit={createLibrary}>
          <input aria-label="New library name" placeholder="New library name" maxLength={100} value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button type="submit">Add</button>
        </form>
        <p className="card-desc" style={{ marginTop: "0.75rem" }}>
          Deleting a library keeps its outfits — they just become unfiled.
        </p>
      </aside>

      <div className="library-content">
        <h1>{title}</h1>
        <div aria-live="polite">{error && <div className="form-error">{error}</div>}</div>
        {loadError ? (
          <div className="empty-state">
            <p>{loadError}</p>
            <button onClick={() => { refreshLibraries(); loadOutfits(); }}>Try again</button>
          </div>
        ) : outfits === null ? (
          <div className="skeleton-grid">
            <div className="skeleton-card" />
          </div>
        ) : outfits.length === 0 ? (
          <div className="empty-state">
            <h3>Nothing saved here yet</h3>
            <p>Save an outfit from Suggestions and it will show up here.</p>
          </div>
        ) : (
          <div className="grid">
            {outfits.map((outfit) => (
              <div className="card" key={outfit.id}>
                <div className="suggestion-images outfit-grid">
                  {outfit.items.map((item) => (
                    <AuthImage key={item.id} src={item.thumb_url} alt={item.description || item.category} className="outfit-thumb" />
                  ))}
                </div>
                <div className="card-body">
                  <h3>{outfit.name}</h3>
                  <p className="harmony-tag">
                    {outfit.occasion || "any occasion"} · {outfit.color_harmony.replace("_", " ") || "no scheme"}
                  </p>
                  {outfit.rationale && <p className="card-desc">{outfit.rationale}</p>}
                  <select
                    aria-label={`Move ${outfit.name} to a library`}
                    value={outfit.library_id ?? ""}
                    onChange={(e) => moveOutfit(outfit, e.target.value ? Number(e.target.value) : null)}
                  >
                    <option value="">Unfiled</option>
                    {libraries.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.name}
                      </option>
                    ))}
                  </select>
                  {confirmOutfit === outfit.id ? (
                    <div className="row-buttons">
                      <button className="danger solid" onClick={() => deleteOutfit(outfit.id)}>
                        Yes, delete
                      </button>
                      <button className="secondary" onClick={() => setConfirmOutfit(null)}>
                        Keep
                      </button>
                    </div>
                  ) : (
                    <div className="row-buttons">
                      <button className="danger" onClick={() => setConfirmOutfit(outfit.id)}>
                        Delete
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
