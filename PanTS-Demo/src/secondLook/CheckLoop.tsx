import { useCallback, useEffect, useRef, useState } from "react";
import { IconBook2 } from "@tabler/icons-react";
import AnswerButtons, { useAnswerKeys } from "./AnswerButtons";
import SliceImages from "./SliceImages";
import { type Answer, type ApiResult, type CheckItem, type Progress, type Tap, type VoteBody, type Volunteer, fetchNext, imageSrc, postVote } from "./api";
import GuideOverlay from "./guide/GuideOverlay";
import { useGuide } from "./guide/useGuide";
import { plural } from "./format";
import { type AnswerSource, useCareTracker } from "./pointerCare";

// Step 3: the real checks. One outline at a time; the answer is saved and the next one loads. There is no right or wrong
// feedback here on purpose: about 1 in 5 checks has a known answer, mixed in unannounced, and that is how each
// volunteer's accuracy is measured. The answer time runs from when all three pictures have loaded to the answer, leaving
// out any time spent in the Guide. The reference picture and the Guide both come from the teaching scan (case 26), so
// neither says anything about the check on screen. Each answer also carries a four-number summary of how the pointer
// behaved over the same span (pointerCare.ts), for the care signals.

/** What failed, and what "Try again" repeats: the vote that was not saved, or (with no vote) loading the next check. */
// 2026-12-05 ("more minimal, one thing at once"): the bar holds only who is checking, the count, Guide and Finish; the
// check shows the organ, where to look, a small correct example, the three pictures and the three answers. The hours
// link and the case viewer link moved off this screen (hours are on the thank-you screen).

type Problem = { message: string; vote: VoteBody | null };

/** Why the volunteer cannot carry on here: the server wants the practice first, or no longer knows this volunteer. */
export type LostReason = "tutorial" | "volunteer";

/** The server refusals that send the volunteer elsewhere, by their `reason` code. */
const lostReason = (res: { ok: false; status: number; reason?: string }): LostReason | null =>
	res.status === 409 && res.reason === "tutorial_needed" ? "tutorial"
		: res.status === 404 && res.reason === "no_such_volunteer" ? "volunteer"
			: null;

/**
 * Vote refusals where this check is simply over and the next one should load: already answered (the vote was saved
 * before), or the check itself is gone or not a real check. Anything else keeps the check on screen with a message.
 */
const SKIP_REASONS = new Set(["repeat_vote", "no_such_item", "bad_item", "tutorial_item"]);
const skipsCheck = (res: { status: number; reason?: string }) => (res.reason ? SKIP_REASONS.has(res.reason) : res.status === 409);

const NETWORK = "We could not reach the server. Check your connection and try again.";

export default function CheckLoop({ volunteer, onFinish, onSwitch, onLost }: {
	volunteer: Volunteer;
	/** `done` is the volunteer's total; `session` is how many were answered this time. */
	onFinish: (done: number, session: number) => void;
	onSwitch: () => void;
	/** The server says this volunteer cannot check yet (practice first) or does not exist any more. */
	onLost: (why: LostReason) => void;
}) {
	// undefined while loading, null when nothing is left to check.
	const [item, setItem] = useState<CheckItem | null | undefined>(undefined);
	const [done, setDone] = useState(0);
	const [session, setSession] = useState(0);
	const [tap, setTap] = useState<Tap | null>(null);
	const [ready, setReady] = useState(false);
	const [busy, setBusy] = useState(false);
	const [problem, setProblem] = useState<Problem | null>(null);
	const shownAt = useRef<number | null>(null);
	// Two quick key presses land before the busy state re-renders; this stops the second one.
	const sending = useRef(false);
	// The latest onLost, so a new callback from the parent does not reload the check.
	const lost = useRef(onLost);
	useEffect(() => { lost.current = onLost; }, [onLost]);
	// The Guide: fetched the first time it is opened, and it reopens on the screen it was left on.
	const [guideOpen, setGuideOpen] = useState(false);
	const [guideWanted, setGuideWanted] = useState(false);
	const [guideScreen, setGuideScreen] = useState<number | null>(null);
	const guide = useGuide(guideWanted);
	const pausedAt = useRef<number | null>(null);
	const care = useCareTracker();

	const openGuide = () => {
		care.pause();
		pausedAt.current = performance.now();
		setGuideWanted(true);
		setGuideOpen(true);
	};
	const closeGuide = useCallback(() => {
		const now = performance.now();
		// The answer clock skips the time the Guide was open (from when it opened, or from when the pictures finished
		// loading, if that happened while it was open).
		if (shownAt.current !== null && pausedAt.current !== null) shownAt.current += now - Math.max(pausedAt.current, shownAt.current);
		pausedAt.current = null;
		care.resume();
		setGuideOpen(false);
	}, [care]);

	const applyNext = useCallback((res: ApiResult<{ item: CheckItem | null; progress: Progress }>) => {
		if (!res.ok) {
			const why = lostReason(res);
			if (why) return lost.current(why);
			setProblem({ message: res.status === 0 ? NETWORK : `The next check could not load. ${res.message}`, vote: null });
			return;
		}
		setProblem(null);
		setTap(null);
		setGuideScreen(null);
		setReady(false);
		shownAt.current = null;
		setItem(res.data.item);
		if (typeof res.data.progress?.done === "number") setDone(res.data.progress.done);
	}, []);

	const loadNext = useCallback(async () => applyNext(await fetchNext(volunteer.id)), [applyNext, volunteer.id]);

	useEffect(() => {
		let cancelled = false;
		void fetchNext(volunteer.id).then((res) => { if (!cancelled) applyNext(res); });
		return () => { cancelled = true; };
	}, [applyNext, volunteer.id]);

	const onSettled = useCallback(() => {
		shownAt.current = performance.now();
		care.start();
		setReady(true);
	}, [care]);

	const submit = useCallback(async (vote: VoteBody) => {
		if (sending.current) return;
		sending.current = true;
		setBusy(true);
		setProblem(null);
		const res = await postVote(vote);
		if (res.ok) {
			setSession((n) => n + 1);
			if (typeof res.data.progress?.done === "number") setDone(res.data.progress.done);
		} else if (!skipsCheck(res)) {
			sending.current = false;
			setBusy(false);
			const why = lostReason(res);
			if (why) return lost.current(why);
			setProblem({ message: res.status === 0 ? NETWORK : `Your answer could not be saved. ${res.message}`, vote });
			return;
		}
		// This check is answered: it cannot be answered again while the next one loads (or fails to).
		setReady(false);
		await loadNext();
		sending.current = false;
		setBusy(false);
	}, [loadNext]);

	const retry = () => {
		if (problem?.vote) void submit(problem.vote);
		else void loadNext();
	};

	const answer = useCallback((value: Answer, source: AnswerSource) => {
		if (!item || !ready || busy || guideOpen || shownAt.current === null) return;
		const elapsed = Math.max(0, Math.round(performance.now() - shownAt.current));
		void submit({ volunteer_id: volunteer.id, item_id: item.id, answer: value, tap, elapsed_ms: elapsed, pointer: care.read(source) });
	}, [item, ready, busy, guideOpen, tap, submit, volunteer.id, care]);
	const answerByButton = useCallback((value: Answer) => answer(value, "button"), [answer]);
	const answerByKey = useCallback((value: Answer) => answer(value, "keys"), [answer]);

	useAnswerKeys(answerByKey, !!item && ready && !busy && !guideOpen);

	const counter = (
		<span className="sl-count" role="status" aria-live="polite" data-testid="check-count">{plural(done, "check")} done</span>
	);

	return (
		<div className="sl-loop">
			<div className="sl-loop-bar">
				<div className="sl-loop-who">
					<span className="sl-muted"><strong>{volunteer.nickname}</strong></span>
					<button type="button" className="sl-link-btn sl-link-btn--muted" onClick={onSwitch}>Not you?</button>
				</div>
				<div className="sl-loop-actions">
					{counter}
					<button type="button" className="sl-btn sl-btn--quiet" aria-haspopup="dialog" onClick={openGuide}>
						<IconBook2 size={18} aria-hidden="true" />Guide
					</button>
					<button type="button" className="sl-btn sl-btn--quiet" onClick={() => onFinish(done, session)}>Finish</button>
				</div>
			</div>

			{problem && (
				<p className="sl-banner sl-banner--error" role="alert">
					{problem.message} <button type="button" className="sl-link-btn" onClick={retry}>Try again</button>
				</p>
			)}

			{item === undefined && !problem && <p className="sl-page-note" role="status">Getting the next check ready…</p>}

			{item === null && (
				<section className="sl-card sl-empty" aria-labelledby="sl-all-done">
					<h2 id="sl-all-done" className="sl-h2">You've checked everything for now</h2>
					<p>Thank you. There are no more outlines waiting for you right now. New ones will appear here as more scans are prepared.</p>
					<button type="button" className="sl-btn sl-btn--primary" onClick={() => onFinish(done, session)}>Finish</button>
				</section>
			)}

			{item && (
				<section className="sl-card sl-check" aria-labelledby="sl-check-title" data-testid="check">
					<div className="sl-item" key={item.id}>
						<div className="sl-check-head">
							<div className="sl-check-text">
								<h2 id="sl-check-title" className="sl-organ">{item.structure_label}</h2>
								{item.where && <p className="sl-where" data-testid="check-where">{item.where}</p>}
								<p className="sl-question">Does the cyan line follow its edge in all three pictures?</p>
							</div>
							{item.reference_url && (
								<figure className="sl-reference" data-testid="check-reference">
									<img
										src={imageSrc(item.reference_url)}
										alt={`For comparison, a correct outline of the ${item.structure_label.toLowerCase()} on a different scan`}
									/>
									<figcaption>A correct {item.structure_label.toLowerCase()}</figcaption>
								</figure>
							)}
						</div>
						<SliceImages images={item.images} label={item.structure_label} tap={tap} onTap={setTap} onSettled={onSettled} />
						<AnswerButtons onAnswer={answerByButton} disabled={!ready || busy} />
						<p className="sl-visually-hidden" role="status">
							{busy ? "Saving your answer…" : ready ? "" : problem ? "" : "Loading the pictures…"}
						</p>
					</div>
				</section>
			)}

			{guideOpen && (
				<GuideOverlay
					guide={guide.guide}
					error={guide.error}
					onRetry={guide.retry}
					screen={guideScreen}
					structure={item?.structure}
					onScreen={setGuideScreen}
					onClose={closeGuide}
				/>
			)}
		</div>
	);
}
