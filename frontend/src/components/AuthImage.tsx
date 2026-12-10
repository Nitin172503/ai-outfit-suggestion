import { useEffect, useRef, useState } from "react";
import { fetchBlob } from "../api/client";

// Photos are private, so <img src> can't fetch them (browsers don't attach the
// Authorization header to image requests). Fetch with the token, hand the
// <img> an object URL, and remember it so a photo is only downloaded once.
const cache = new Map<string, string>();

export function clearImageCache() {
  cache.forEach((url) => URL.revokeObjectURL(url));
  cache.clear();
}

export default function AuthImage({ src, alt, className }: { src: string; alt: string; className?: string }) {
  const holder = useRef<HTMLDivElement>(null);
  const [url, setUrl] = useState<string | null>(cache.get(src) ?? null);
  const [failed, setFailed] = useState(false);
  const [visible, setVisible] = useState(cache.has(src));

  // Don't download photos that are far below the fold.
  useEffect(() => {
    if (visible || !holder.current) return;
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { rootMargin: "300px" }
    );
    obs.observe(holder.current);
    return () => obs.disconnect();
  }, [visible]);

  useEffect(() => {
    if (!visible) return;
    const cached = cache.get(src);
    if (cached) {
      setUrl(cached);
      return;
    }
    let cancelled = false;
    setFailed(false);
    fetchBlob(src)
      .then((blob) => {
        const objectUrl = URL.createObjectURL(blob);
        cache.set(src, objectUrl);
        if (!cancelled) setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [src, visible]);

  return (
    <div ref={holder} className={`auth-image${url ? " loaded" : ""}${failed ? " failed" : ""} ${className ?? ""}`}>
      {url ? <img src={url} alt={alt} /> : failed ? <span className="auth-image-error">Photo unavailable</span> : null}
    </div>
  );
}
