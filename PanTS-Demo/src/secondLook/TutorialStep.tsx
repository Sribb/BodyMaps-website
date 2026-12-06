import { useCallback, useEffect, useRef, useState } from "react";
import { IconBook2 } from "@tabler/icons-react";
import AnswerButtons, { useAnswerKeys } from "./AnswerButtons";
import GuideOverlay from "./guide/GuideOverlay";
import { useGuide } from "./guide/useGuide";
import PracticeCompare from "./PracticeCompare";
import { scrollBehavior } from "../helpers/motion";
import SliceImages from "./SliceImages";
import { type Answer, type Tap, type TutorialItem, type Volunteer, answerLabel, fetchTutorial, finishTutorial, isCorrect } from "./api";

// Step 2: practice examples with known answers, all from the teaching scan (case 26), which is never checked. One thing
// at a time: the question with its three pictures, then (in place of it) the feedback: right or not, their outline next
// to the correct one with any mistake circled, and why. This is the only place answers are marked right or wrong: the
// real checks hide which ones have known answers.

const TRUTH_TEXT: Record<Answer, string> = {
	right: "This outline looks right.",
	too_much: "This outline covers too much.",
	too_little: "This outline misses part of the organ.",
};

function feedback(truth: Answer, answer: Answer): { title: string; detail: string } {
	if (!isCorrect(truth, answer)) {
		return { title: "Not quite.", detail: truth === "right" ? "This outline is actually fine." : TRUTH_TEXT[truth] };
	}
	if (truth === "right" || answer === truth) return { title: "That's right.", detail: TRUTH_TEXT[truth] };
	return { title: "Good catch.", detail: `Something is off here. To be exact, ${TRUTH_TEXT[truth].charAt(0).toLowerCase()}${TRUTH_TEXT[truth].slice(1)}` };
}

export default function TutorialStep({ volunteer, onDone }: { volunteer: Volunteer; onDone: () => void }) {
	const [items, setItems] = useState<TutorialItem[] | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [index, setIndex] = useState(0);
	const [tap, setTap] = useState<Tap | null>(null);
	const [answers, setAnswers] = useState<Answer[]>([]);
	const [finishing, setFinishing] = useState(false);
	const [finishError, setFinishError] = useState<string | null>(null);
	const nextButton = useRef<HTMLButtonElement>(null);
	const feedbackBox = useRef<HTMLDivElement>(null);
	// The Guide, as in the checks: the Learn screens again over the practice, fetched the first time it is opened.
	const [guideOpen, setGuideOpen] = useState(false);
	const [guideWanted, setGuideWanted] = useState(false);
	const [guideScreen, setGuideScreen] = useState<number | null>(null);
	const guide = useGuide(guideWanted);
	const openGuide = () => { setGuideWanted(true); setGuideOpen(true); };
	const closeGuide = useCallback(() => setGuideOpen(false), []);

	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		let cancelled = false;
		void fetchTutorial().then((res) => {
			if (cancelled) return;
			setLoadError(res.ok ? null : res.message);
			if (res.ok) setItems(res.data.items);
		});
		return () => { cancelled = true; };
	}, [attempt]);
	const reload = () => { setLoadError(null); setAttempt((n) => n + 1); };

	const item = items?.[index];
	const answer = answers[index] as Answer | undefined;
	const last = items ? index === items.length - 1 : false;

	const choose = useCallback((value: Answer) => {
		if (!item || answers[index] !== undefined) return;
		setAnswers((prev) => { const next = [...prev]; next[index] = value; return next; });
	}, [item, answers, index]);
	useAnswerKeys(choose, !!item && answer === undefined && !guideOpen);

	// Once the feedback shows, it scrolls into view from its top, and the next step is one key press away.
	useEffect(() => {
		if (answer === undefined) return;
		nextButton.current?.focus({ preventScroll: true });
		feedbackBox.current?.scrollIntoView?.({ block: "start", behavior: scrollBehavior() });
	}, [answer]);

	const next = async () => {
		if (!items) return;
		if (!last) {
			setIndex((i) => i + 1);
			setTap(null);
			setGuideScreen(null);
			return;
		}
		if (finishing) return;
		setFinishing(true);
		setFinishError(null);
		const res = await finishTutorial(volunteer.id);
		setFinishing(false);
		if (!res.ok) return setFinishError(res.message);
		onDone();
	};

	if (loadError) {
		return (
			<p className="sl-banner sl-banner--error" role="alert">
				The practice examples could not load. {loadError}{" "}
				<button type="button" className="sl-link-btn" onClick={reload}>Try again</button>
			</p>
		);
	}
	if (!items) return <p className="sl-page-note" role="status">Getting the practice examples ready…</p>;
	if (!item) return <p className="sl-page-note" role="status">There are no practice examples yet. Please check back soon.</p>;

	const result = answer !== undefined ? feedback(item.truth, answer) : null;
	const score = answers.filter((a, i) => a !== undefined && isCorrect(items[i].truth, a)).length;

	return (
		<section className="sl-card sl-check" aria-labelledby="sl-tutorial-title" data-testid="tutorial">
			<div className="sl-check-top">
				<span className="sl-eyebrow">Practice, example {index + 1} of {items.length}</span>
				<div className="sl-check-top-end">
					<ol className="sl-dots" aria-hidden="true">
						{items.map((it, i) => <li key={it.id} className={i < index ? "is-done" : i === index ? "is-now" : ""} />)}
					</ol>
					<button type="button" className="sl-btn sl-btn--quiet" aria-haspopup="dialog" onClick={openGuide}>
						<IconBook2 size={18} aria-hidden="true" />Guide
					</button>
				</div>
			</div>

			{!result || answer === undefined ? (
				<div className="sl-item" key={item.id}>
					<h2 id="sl-tutorial-title" className="sl-organ">{item.structure_label}</h2>
					<p className="sl-question">Does the cyan line follow the {item.structure_label.toLowerCase()}'s edge in all three pictures?</p>
					<SliceImages images={item.images} label={item.structure_label} tap={tap} onTap={setTap} />
					<AnswerButtons onAnswer={choose} disabled={false} />
				</div>
			) : (
				<div
					ref={feedbackBox}
					key={`${item.id}-feedback`}
					className={`sl-item sl-feedback ${isCorrect(item.truth, answer) ? "sl-feedback--yes" : "sl-feedback--no"}`}
					role="status"
					data-testid="tutorial-feedback"
				>
					<h2 id="sl-tutorial-title" className="sl-feedback-title">{result.title}</h2>
					<p className="sl-feedback-sub">You said "{answerLabel(answer)}". {result.detail}</p>
					<PracticeCompare key={item.id} item={item} />
					<p className="sl-feedback-why">{item.explanation}</p>
					{last && (
						<p className="sl-feedback-why sl-feedback-last">
							You got {score} of {items.length} right. From now on you will not see whether each answer was right. Some
							checks have known answers, and keeping them hidden is how we make sure the results can be trusted.
						</p>
					)}
					{finishError && <p className="sl-banner sl-banner--error" role="alert">{finishError}</p>}
					<div className="sl-next-row">
						<button ref={nextButton} type="button" className="sl-btn sl-btn--primary sl-btn--big" onClick={() => void next()} aria-disabled={finishing || undefined}>
							{last ? (finishing ? "Starting…" : "Start checking") : "Next example"}
						</button>
					</div>
				</div>
			)}

			{guideOpen && (
				<GuideOverlay
					guide={guide.guide}
					error={guide.error}
					onRetry={guide.retry}
					screen={guideScreen}
					structure={item.structure}
					onScreen={setGuideScreen}
					onClose={closeGuide}
				/>
			)}
		</section>
	);
}
