import { useCallback, useEffect, useState } from "react";
import { type Guide, fetchGuide } from "../api";

/** The learning guide, fetched once `enabled` turns true and kept after that. */
export function useGuide(enabled: boolean) {
	const [guide, setGuide] = useState<Guide | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [attempt, setAttempt] = useState(0);
	const have = guide !== null;

	useEffect(() => {
		if (!enabled || have) return;
		let cancelled = false;
		void fetchGuide().then((res) => {
			if (cancelled) return;
			if (res.ok) {
				setGuide({ maps: res.data.maps ?? [], structures: res.data.structures ?? [], mistakes: res.data.mistakes ?? [] });
				setError(null);
			} else {
				setError(res.status === 0 ? "We could not reach the server. Check your connection and try again." : res.message);
			}
		});
		return () => { cancelled = true; };
	}, [enabled, have, attempt]);

	const retry = useCallback(() => { setError(null); setAttempt((n) => n + 1); }, []);
	return { guide, error, retry };
}
