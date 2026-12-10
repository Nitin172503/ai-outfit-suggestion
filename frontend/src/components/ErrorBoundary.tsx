import { Component, type ReactNode } from "react";

export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error("Unhandled UI error", error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="fullscreen-message">
        <h1>Something went wrong</h1>
        <p>An unexpected error stopped this page from loading. Your data is safe.</p>
        <button onClick={() => window.location.assign("/")}>Reload the app</button>
      </div>
    );
  }
}
