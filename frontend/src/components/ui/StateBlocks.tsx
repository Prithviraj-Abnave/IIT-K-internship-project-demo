"use client";

import React from "react";

export function LoadingBlock({ label = "Loading workspace data..." }: { label?: string }) {
  return (
    <div className="card" role="status" aria-live="polite">
      <p className="muted">{label}</p>
    </div>
  );
}

export function ErrorBlock({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="notice-banner danger" role="alert">
      <strong>{title}:</strong> {message}
      {onRetry ? (
        <div style={{ marginTop: 8 }}>
          <button type="button" className="btn" onClick={onRetry}>
            Retry
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function EmptyBlock({ title, description }: { title: string; description: string }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      <p className="muted">{description}</p>
    </div>
  );
}

export function ScaffoldBanner({ area, detail }: { area: string; detail: string }) {
  return (
    <div className="notice-banner warn">
      <span className="badge scaffold" style={{ marginRight: 8 }}>
        Planned Feature
      </span>
      <strong>{area}:</strong> {detail}
    </div>
  );
}
