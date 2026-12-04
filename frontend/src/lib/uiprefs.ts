"use client";

/* Front-end display preferences, the web form of the Access front-end file's own settings
   (SettingsFE / saved window sizes). Stored per browser, like the Access settings lived per
   front-end copy; they never touch the database. */

const ARROWS_KEY = "mclabor.navArrows";       // Toggle Arrows (Access: frmTrackingEdit arrows on/off)
const ALERTS_KEY = "mclabor.showAlerts";      // Show Alerts (Access: SettingsFE.ShowAlerts)
const ZOOM_KEY = "mclabor.screenZoom";        // Screen Size (Access: saved stretched-window presets)
const ZOOM_PRESETS_KEY = "mclabor.screenZoomPresets";

export const ARROWS_EVENT = "mclabor:navArrows";

function read(key: string): string | null {
  try { return window.localStorage.getItem(key); } catch { return null; }
}

function write(key: string, value: string): void {
  try { window.localStorage.setItem(key, value); } catch { /* private window */ }
}

export function navArrowsOn(): boolean {
  return read(ARROWS_KEY) !== "off";
}

export function toggleNavArrows(): boolean {
  const next = !navArrowsOn();
  write(ARROWS_KEY, next ? "on" : "off");
  try { window.dispatchEvent(new Event(ARROWS_EVENT)); } catch { /* ssr */ }
  return next;
}

export function showAlertsOn(): boolean {
  return read(ALERTS_KEY) !== "off";  // Access shipped with it on
}

export function setShowAlerts(on: boolean): void {
  write(ALERTS_KEY, on ? "on" : "off");
}

const DEFAULT_PRESETS = [90, 110, 120, 135];

export function zoomPresets(): number[] {
  try {
    const raw = read(ZOOM_PRESETS_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr) && arr.length === 4 && arr.every((n) => typeof n === "number" && n >= 60 && n <= 200)) return arr;
    }
  } catch { /* fall through */ }
  return [...DEFAULT_PRESETS];
}

export function currentZoom(): number {
  const n = Number(read(ZOOM_KEY));
  return n >= 60 && n <= 200 ? n : 100;
}

export function applyZoom(pct: number): void {
  const v = Math.min(200, Math.max(60, Math.round(pct)));
  write(ZOOM_KEY, String(v));
  try { document.documentElement.style.fontSize = v === 100 ? "" : `${v}%`; } catch { /* ssr */ }
}

export function saveZoomPreset(index: number, pct: number): number[] {
  const presets = zoomPresets();
  presets[index] = Math.min(200, Math.max(60, Math.round(pct)));
  write(ZOOM_PRESETS_KEY, JSON.stringify(presets));
  return presets;
}

/** Re-apply the saved size when a page loads (called once from the shell). */
export function initZoom(): void {
  const v = currentZoom();
  if (v !== 100) {
    try { document.documentElement.style.fontSize = `${v}%`; } catch { /* ssr */ }
  }
}
