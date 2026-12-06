import { useRef } from "react";
import { createPortal } from "react-dom";
import { IconX } from "@tabler/icons-react";
import { useBackdropDismiss, useDialogFocus } from "../../hooks/useDialogFocus";
import type { Guide } from "../api";
import LearnScreens from "./LearnScreens";
import { buildScreens, screenFor } from "./screens";
import "./guide.css";

// The Learn screens again, over the check, for a volunteer who wants a reminder. It is a modal dialog through the site's
// shared dialog hook: focus moves in and stays in, Escape closes it, the page behind stops scrolling, and focus goes back
// to the Guide button. The check underneath stays mounted, so its tapped spot is still there afterwards. With no screen
// chosen yet it opens on the organ being checked (`structure`), so help is one click away.

export default function GuideOverlay({ guide, error, onRetry, screen, structure, onScreen, onClose }: {
	guide: Guide | null;
	error: string | null;
	onRetry: () => void;
	/** The screen the volunteer left it on, or null to open on `structure`'s screen. */
	screen: number | null;
	structure?: string;
	onScreen: (screen: number) => void;
	onClose: () => void;
}) {
	const dialog = useRef<HTMLDivElement>(null);
	const closeButton = useRef<HTMLButtonElement>(null);
	useDialogFocus(true, dialog, { initialFocus: closeButton, onEscape: onClose });
	const backdrop = useBackdropDismiss(onClose);

	return createPortal(
		<div className="sl-overlay" role="presentation" {...backdrop}>
			<div ref={dialog} className="sl-overlay-box" role="dialog" aria-modal="true" aria-label="Guide" data-testid="guide-overlay">
				<div className="sl-overlay-head">
					<span className="sl-overlay-title">Guide</span>
					<button ref={closeButton} type="button" className="sl-overlay-x" aria-label="Close the guide" onClick={onClose}>
						<IconX size={20} aria-hidden="true" />
					</button>
				</div>
				<div className="sl-overlay-body">
					{error && (
						<p className="sl-banner sl-banner--error" role="alert">
							The guide could not load. {error} <button type="button" className="sl-link-btn" onClick={onRetry}>Try again</button>
						</p>
					)}
					{!error && !guide && <p className="sl-page-note" role="status">Opening the guide…</p>}
					{guide && <LearnScreens guide={guide} screen={screen ?? screenFor(buildScreens(guide), structure)} onScreen={onScreen} finishLabel="Back to the check" onFinish={onClose} />}
				</div>
			</div>
		</div>,
		document.body,
	);
}
