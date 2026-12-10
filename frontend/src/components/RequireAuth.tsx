import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function RequireAuth({ children }: { children: ReactNode }) {
  const { status, retry } = useAuth();
  if (status === "loading") return <div className="page-loading">Loading…</div>;
  if (status === "offline") {
    return (
      <div className="fullscreen-message">
        <h1>Can't reach the server</h1>
        <p>We couldn't load your account. Check your connection, then try again.</p>
        <button onClick={retry}>Try again</button>
      </div>
    );
  }
  if (status === "anon") return <Navigate to="/login" replace />;
  return <>{children}</>;
}
