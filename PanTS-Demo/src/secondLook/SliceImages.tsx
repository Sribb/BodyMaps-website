import { type KeyboardEvent, type MouseEvent, useEffect, useId, useRef, useState } from "react";
import { type Tap, imageSrc } from "./api";

// The three pictures of one outline, side by side on a wide screen and stacked on a phone. Clicking or tapping a
// picture drops a marker where the problem is; doing it again moves the marker. From the keyboard, Enter or Space puts
// the marker in the middle of the focused picture and the arrow keys move it. `onSettled` fires once every picture has
// loaded or failed, which is when the answer timer starts.

const STEP = 0.04;
const clamp = (v: number) => Math.min(1, Math.max(0, v));
const round = (v: number) => Math.round(v * 1000) / 1000;

export default function SliceImages({ images, label, tap, onTap, onSettled }: {
	images: string[];
	/** The structure's name, for the alt text. */
	label: string;
	tap: Tap | null;
	onTap: (tap: Tap | null) => void;
	onSettled?: () => void;
}) {
	const hintId = useId();
	const imgs = useRef<(HTMLImageElement | null)[]>([]);
	const [loaded, setLoaded] = useState<Record<number, "ok" | "failed">>({});
	// How many times each picture has been asked for again after it failed.
	const [attempts, setAttempts] = useState<Record<number, number>>({});
	const settledOnce = useRef(false);
	const count = images.length;
	const settled = Object.keys(loaded).length >= count;
	const failed = Object.values(loaded).filter((v) => v === "failed").length;

	useEffect(() => {
		if (!settled || settledOnce.current) return;
		settledOnce.current = true;
		onSettled?.();
	}, [settled, onSettled]);

	const mark = (k: number, status: "ok" | "failed") => setLoaded((prev) => (prev[k] === status ? prev : { ...prev, [k]: status }));

	const reloadFailed = () => {
		const again = Object.entries(loaded).filter(([, v]) => v === "failed").map(([k]) => Number(k));
		setAttempts((prev) => ({ ...prev, ...Object.fromEntries(again.map((k) => [k, (prev[k] ?? 0) + 1])) }));
		setLoaded((prev) => Object.fromEntries(Object.entries(prev).filter(([, v]) => v === "ok")));
	};

	const place = (k: number, x: number, y: number) => onTap({ image_index: k, x: round(clamp(x)), y: round(clamp(y)) });

	const onClick = (event: MouseEvent<HTMLButtonElement>, k: number) => {
		const rect = imgs.current[k]?.getBoundingClientRect();
		// A click from the keyboard (Enter or Space) has no pointer position: use the middle, or keep the spot already
		// on this picture.
		if (event.detail === 0 || !rect || rect.width === 0 || rect.height === 0) {
			if (tap?.image_index !== k) place(k, 0.5, 0.5);
			return;
		}
		place(k, (event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height);
	};

	const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, k: number) => {
		const moves: Record<string, [number, number]> = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] };
		const move = moves[event.key];
		if (move) {
			event.preventDefault();
			const from = tap?.image_index === k ? tap : { x: 0.5, y: 0.5 };
			place(k, from.x + move[0], from.y + move[1]);
		} else if (event.key === "Escape" && tap?.image_index === k) {
			event.preventDefault();
			onTap(null);
		}
	};

	return (
		<div className="sl-slices-wrap">
			<ul className="sl-slices" aria-label={`Three pictures of the ${label.toLowerCase()}`}>
				{images.map((url, k) => {
					const state = loaded[k];
					const tries = attempts[k] ?? 0;
					const src = tries > 0 ? `${imageSrc(url)}${url.includes("?") ? "&" : "?"}try=${tries}` : imageSrc(url);
					return (
						<li key={k}>
							<button
								type="button"
								className={`sl-slice ${tap?.image_index === k ? "sl-slice--marked" : ""}`}
								aria-describedby={hintId}
								onClick={(e) => onClick(e, k)}
								onKeyDown={(e) => onKeyDown(e, k)}
							>
								<span className={`sl-slice-frame ${state === undefined ? "is-loading" : state === "failed" ? "is-failed" : ""}`}>
									<img
										key={`${k}-${tries}`}
										ref={(el) => { imgs.current[k] = el; }}
										src={src}
										alt={`${label}, picture ${k + 1} of ${count}, with the computer's outline drawn as a cyan line`}
										draggable={false}
										onLoad={() => mark(k, "ok")}
										onError={() => mark(k, "failed")}
									/>
									{state === "failed" && <span className="sl-slice-failed">This picture did not load.</span>}
									{tap?.image_index === k && (
										<span className="sl-marker" aria-hidden="true" style={{ left: `${tap.x * 100}%`, top: `${tap.y * 100}%` }} />
									)}
								</span>
								<span className="sl-slice-caption" aria-hidden="true">Picture {k + 1}</span>
							</button>
						</li>
					);
				})}
			</ul>
			<div className="sl-tap-row">
				<p id={hintId} className="sl-tap-hint" aria-live="polite">
					{tap
						? `You marked a spot on picture ${tap.image_index + 1}. Click again to move it.`
						: "Optional: click the spot that looks wrong."}
				</p>
				{tap && <button type="button" className="sl-link-btn" onClick={() => onTap(null)}>Clear the mark</button>}
			</div>
			{failed > 0 && (
				<p className="sl-banner sl-banner--error" role="alert">
					{failed === 1 ? "One picture did not load." : `${failed} pictures did not load.`}{" "}
					<button type="button" className="sl-link-btn" onClick={reloadFailed}>Load them again</button>
				</p>
			)}
		</div>
	);
}
