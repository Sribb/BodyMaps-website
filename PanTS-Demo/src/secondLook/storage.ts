// The volunteer id this browser is using, so a returning volunteer picks up where they stopped. Storage can be missing
// or throw (a private window, blocked site data), so every access is guarded and the page works without it.

export const VOLUNTEER_KEY = "secondLook.volunteerId";

export function readVolunteerId(): string | null {
	try {
		const value = localStorage.getItem(VOLUNTEER_KEY);
		return value && value.trim() ? value : null;
	} catch {
		return null;
	}
}

export function saveVolunteerId(id: string): void {
	try {
		localStorage.setItem(VOLUNTEER_KEY, id);
	} catch {
		/* storage is unavailable: the volunteer simply joins again next time */
	}
}

export function clearVolunteerId(): void {
	try {
		localStorage.removeItem(VOLUNTEER_KEY);
	} catch {
		/* nothing to clear */
	}
}
