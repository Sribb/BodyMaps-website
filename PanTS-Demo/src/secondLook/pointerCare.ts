import { useEffect, useMemo, useRef } from "react";

// How the pointer behaved during one check, sent with the answer for the care signals
// (flask-server/services/second_look_care.py): time over the three pictures, how far the pointer moved, how often it
// rested, and whether the answer came from a mouse, touch, pen or the keyboard. Only these four numbers leave the page,
// never the path itself. Counting runs from when the pictures have loaded to the answer and stops while the Guide is
// open, the same span as the answer time.

export type AnswerInput = "mouse" | "touch" | "pen" | "keyboard";
export type PointerSummary = { on_images_ms: number; travel_px: number; pauses: number; input: AnswerInput };
/** Where the answer came from: an answer button (pressed by pointer, or by Enter on a focused button) or the 1-2-3 keys. */
export type AnswerSource = "button" | "keys";

/** A gap of this long between pointer moves counts as one rest. */
export const PAUSE_MS = 300;
/** A button answer counts as a pointer answer when a pointer was pressed this recently; otherwise it was the keyboard. */
const RECENT_PRESS_MS = 1500;
/** The three pictures of a check (SliceImages). */
const PICTURES = ".sl-slices";

const kindOf = (raw: unknown): AnswerInput => (raw === "touch" || raw === "pen" ? raw : "mouse");
const overPictures = (target: EventTarget | null) => target instanceof Element && target.closest(PICTURES) !== null;
const coord = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);

type State = {
	active: boolean;
	travel: number;
	pauses: number;
	onImages: number;
	inside: boolean;
	insideSince: number;
	last: { x: number; y: number; t: number } | null;
	press: { kind: AnswerInput; t: number } | null;
	/** Where the pointer last was, even between checks, to know if it already rests on the new pictures. */
	at: { x: number; y: number } | null;
};

const fresh = (): State => ({
	active: false, travel: 0, pauses: 0, onImages: 0, inside: false, insideSince: 0, last: null, press: null, at: null,
});

export function useCareTracker() {
	const state = useRef<State>(fresh());

	useEffect(() => {
		const s = state.current;
		const setInside = (over: boolean, now: number) => {
			if (s.inside && !over) s.onImages += now - s.insideSince;
			if (!s.inside && over) s.insideSince = now;
			s.inside = over;
		};
		const onMove = (event: Event) => {
			const e = event as PointerEvent;
			const x = coord(e.clientX);
			const y = coord(e.clientY);
			if (x !== null && y !== null) s.at = { x, y };
			if (!s.active) return;
			const now = performance.now();
			if (x !== null && y !== null) {
				if (s.last) {
					s.travel += Math.hypot(x - s.last.x, y - s.last.y);
					if (now - s.last.t >= PAUSE_MS) s.pauses += 1;
				}
				s.last = { x, y, t: now };
			}
			setInside(overPictures(e.target), now);
		};
		const onDown = (event: Event) => {
			s.press = { kind: kindOf((event as PointerEvent).pointerType), t: performance.now() };
		};
		document.addEventListener("pointermove", onMove, { passive: true });
		document.addEventListener("pointerdown", onDown, { passive: true });
		return () => {
			document.removeEventListener("pointermove", onMove);
			document.removeEventListener("pointerdown", onDown);
		};
	}, []);

	return useMemo(() => {
		/** Whether the pointer already rests on the pictures, before it next moves. */
		const restsOnPictures = () => {
			const s = state.current;
			if (!s.at || typeof document.elementFromPoint !== "function") return false;
			return overPictures(document.elementFromPoint(s.at.x, s.at.y));
		};
		return {
			/** The pictures of a new check have loaded: start counting from zero. */
			start() {
				const s = state.current;
				Object.assign(s, { active: true, travel: 0, pauses: 0, onImages: 0, last: null });
				s.inside = restsOnPictures();
				s.insideSince = performance.now();
			},
			/** The Guide opened: stop counting, keeping what was counted. */
			pause() {
				const s = state.current;
				if (!s.active) return;
				if (s.inside) s.onImages += performance.now() - s.insideSince;
				Object.assign(s, { active: false, inside: false, last: null });
			},
			/** The Guide closed: carry on counting. */
			resume() {
				const s = state.current;
				s.active = true;
				s.last = null;
				s.inside = restsOnPictures();
				s.insideSince = performance.now();
			},
			/** The summary for the answer being given now. */
			read(source: AnswerSource): PointerSummary {
				const s = state.current;
				const now = performance.now();
				const onImages = s.onImages + (s.active && s.inside ? now - s.insideSince : 0);
				const pressed = s.press && now - s.press.t <= RECENT_PRESS_MS ? s.press.kind : null;
				return {
					on_images_ms: Math.max(0, Math.round(onImages)),
					travel_px: Math.max(0, Math.round(s.travel)),
					pauses: s.pauses,
					input: source === "keys" || !pressed ? "keyboard" : pressed,
				};
			},
		};
	}, []);
}
