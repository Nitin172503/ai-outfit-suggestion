import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { DEMO_EMAIL } from "../constants";

function message(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback;
}

export default function AccountPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isDemo = user?.email === DEMO_EMAIL;

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [pwBusy, setPwBusy] = useState(false);
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [delPassword, setDelPassword] = useState("");
  const [delConfirm, setDelConfirm] = useState(false);
  const [delBusy, setDelBusy] = useState(false);
  const [delError, setDelError] = useState("");

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    setPwBusy(true);
    setPwMsg(null);
    try {
      await api.post("/api/auth/change-password", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setPwMsg({ ok: true, text: "Password updated." });
    } catch (err) {
      setPwMsg({ ok: false, text: message(err, "Couldn't change your password.") });
    } finally {
      setPwBusy(false);
    }
  }

  async function deleteAccount(e: FormEvent) {
    e.preventDefault();
    setDelBusy(true);
    setDelError("");
    try {
      await api.delete("/api/auth/me", { password: delPassword });
      logout();
      navigate("/", { replace: true });
    } catch (err) {
      setDelError(message(err, "Couldn't delete your account."));
      setDelBusy(false);
    }
  }

  return (
    <div className="page account-page">
      <h1>Account</h1>
      <p className="subtitle" style={{ marginBottom: "1.5rem" }}>
        {user?.full_name ? `${user.full_name} · ` : ""}
        {user?.email}
      </p>

      {isDemo && (
        <div className="form-notice notice-warning">
          You're using the shared demo account, so its password and existence can't be changed. Create your own account to
          keep a private wardrobe.
        </div>
      )}

      <section className="panel">
        <h2>Change password</h2>
        <form className="stack-form" onSubmit={changePassword}>
          <label>
            Current password
            <input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required disabled={isDemo} />
          </label>
          <label>
            New password (at least 8 characters)
            <input type="password" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required disabled={isDemo} />
          </label>
          <div aria-live="polite">{pwMsg && <div className={pwMsg.ok ? "form-notice" : "form-error"}>{pwMsg.text}</div>}</div>
          <div>
            <button type="submit" disabled={pwBusy || isDemo}>
              {pwBusy ? "Saving…" : "Update password"}
            </button>
          </div>
        </form>
      </section>

      <section className="panel danger-zone">
        <h2>Delete account</h2>
        <p className="card-desc">
          Permanently deletes your account, every wardrobe photo, all saved outfits and libraries. This can't be undone.
        </p>
        <form className="stack-form" onSubmit={deleteAccount}>
          <label>
            Confirm with your password
            <input type="password" autoComplete="current-password" value={delPassword} onChange={(e) => setDelPassword(e.target.value)} required disabled={isDemo} />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={delConfirm} onChange={(e) => setDelConfirm(e.target.checked)} disabled={isDemo} />
            I understand my data will be permanently deleted
          </label>
          {delError && <div className="form-error">{delError}</div>}
          <div>
            <button type="submit" className="danger solid" disabled={delBusy || !delConfirm || !delPassword || isDemo}>
              {delBusy ? "Deleting…" : "Delete my account"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
