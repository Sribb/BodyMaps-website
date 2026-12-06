// Small display helpers shared by the volunteer and manager pages.

/** "1 check", "3 checks". */
export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

/** A 0 to 1 share as a whole percent ("72%"), or null when there is no number yet. */
export const percent = (share: number | null | undefined): string | null =>
	share === null || share === undefined || !Number.isFinite(share) ? null : `${Math.round(share * 100)}%`;

/** A 0 to 1 share clamped for drawing a bar. */
export const barWidth = (share: number | null | undefined) =>
	share === null || share === undefined || !Number.isFinite(share) ? 0 : Math.min(100, Math.max(0, share * 100));

/** Time on checks: "1 h 05 min", "12 min", "under a minute", "0 min". */
export function duration(ms: number): string {
	const minutes = Math.floor(Math.max(ms, 0) / 60_000);
	if (minutes < 1) return ms > 0 ? "under a minute" : "0 min";
	const h = Math.floor(minutes / 60);
	const m = minutes % 60;
	return h ? `${h} h ${String(m).padStart(2, "0")} min` : `${m} min`;
}

/** Hours to two decimals, for a service-hours form: "1.08 hours", "1 hour". */
export const decimalHours = (hours: number) => `${Number(hours.toFixed(2)).toLocaleString()} ${hours === 1 ? "hour" : "hours"}`;

/** "2026-11-30" as "November 30, 2026" (read as a calendar date, so no time zone can move it to another day). */
export function longDate(iso: string | null | undefined): string | null {
	const m = iso ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso) : null;
	if (!m) return null;
	return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}

/** "November 28, 2026", or "November 28 to November 30, 2026" style ranges; null before the first check. */
export function dateRange(first: string | null, last: string | null): string | null {
	const a = longDate(first);
	const b = longDate(last);
	if (!a || !b) return a ?? b;
	return a === b ? a : `${a} to ${b}`;
}
