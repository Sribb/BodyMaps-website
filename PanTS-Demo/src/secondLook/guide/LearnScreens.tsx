import { useEffect, useMemo, useRef } from "react";
import { IconArrowLeft, IconArrowRight } from "@tabler/icons-react";
import type { Guide } from "../api";
import { scrollBehavior } from "../../helpers/motion";
import { SECTIONS, buildScreens } from "./screens";
import "./guide.css";

// The Learn screens, one idea per screen, with Back and Next, a thin progress bar and three section tabs (Reading,
// Organs, Answers) to jump between parts. Used twice: as a step between joining and the practice, and inside the Guide
// overlay during the practice and the checks. The parent owns which screen is showing, so the overlay can open on the
// organ being checked.

export default function LearnScreens({ guide, screen, onScreen, finishLabel, onFinish }: {
	guide: Guide;
	screen: number;
	onScreen: (screen: number) => void;
	/** The last screen's button: "Start the practice" in the flow, "Back to the check" in the overlay. */
	finishLabel: string;
	onFinish: () => void;
}) {
	const screens = useMemo(() => buildScreens(guide), [guide]);
	const at = Math.min(Math.max(screen, 0), screens.length - 1);
	const current = screens[at];
	const heading = useRef<HTMLHeadingElement>(null);
	// The screen last shown, so only a real change of screen moves focus (not the first showing, which the overlay or
	// the page handles, and not StrictMode's second run of the effect).
	const shown = useRef(at);
	const last = at === screens.length - 1;

	// A new screen starts at its top, and a keyboard or screen-reader user lands on its title.
	useEffect(() => {
		if (shown.current === at) return;
		shown.current = at;
		heading.current?.focus({ preventScroll: true });
		heading.current?.scrollIntoView?.({ block: "start", behavior: scrollBehavior() });
	}, [at]);

	return (
		<div className="sl-learn" data-testid="learn">
			<div className="sl-learn-top">
				<nav className="sl-tabs" aria-label="Parts of the guide">
					{SECTIONS.map((s) => {
						const first = screens.findIndex((x) => x.section === s.key);
						if (first < 0) return null;
						const on = current.section === s.key;
						return (
							<button key={s.key} type="button" className={`sl-tab ${on ? "is-on" : ""}`} aria-current={on ? "step" : undefined} onClick={() => onScreen(first)}>
								{s.label}
							</button>
						);
					})}
				</nav>
				<span className="sl-step-count">{at + 1} of {screens.length}</span>
			</div>
			<div className="sl-bar" aria-hidden="true"><span style={{ width: `${((at + 1) / screens.length) * 100}%` }} /></div>
			<h2 ref={heading} className="sl-learn-title" tabIndex={-1} aria-label={current.label}>{current.title}</h2>
			<div key={current.key} className="sl-learn-screen">{current.body}</div>
			<div className="sl-learn-nav">
				{at > 0 ? (
					<button type="button" className="sl-btn sl-btn--quiet" onClick={() => onScreen(at - 1)}>
						<IconArrowLeft size={18} aria-hidden="true" />Back
					</button>
				) : <span />}
				<button type="button" className="sl-btn sl-btn--primary" onClick={() => (last ? onFinish() : onScreen(at + 1))}>
					{last ? finishLabel : <>Next<IconArrowRight size={18} aria-hidden="true" /></>}
				</button>
			</div>
		</div>
	);
}
