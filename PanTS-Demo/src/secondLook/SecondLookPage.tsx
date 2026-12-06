import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import home from "../routes/Homepage/Homepage.module.css";
import CheckLoop from "./CheckLoop";
import JoinStep from "./JoinStep";
import LearnStep from "./LearnStep";
import Milestones, { reachedThisSession } from "./Milestones";
import TutorialStep from "./TutorialStep";
import { type Milestone, type Volunteer, fetchHours, fetchVolunteer } from "./api";
import { plural } from "./format";
import { clearVolunteerId, readVolunteerId, saveVolunteerId } from "./storage";
import "./secondLook.css";

// /second-look, the volunteer's side: join with a nickname, learn how to read the pictures (short screens, one idea each),
// practise on known examples, then check outlines one after another until they press Finish. A returning volunteer
// (their id is kept in this browser) carries on where they stopped: one who finished the practice goes straight to the
// checks, where the Guide button reopens the Learn screens; anyone else starts again at Learn. Their hours, milestones
// and printable record live on /second-look/hours (SecondLookHoursPage).

type Stage =
	| { kind: "loading" }
	| { kind: "error"; message: string }
	| { kind: "join"; notice?: string }
	| { kind: "learn"; volunteer: Volunteer }
	| { kind: "tutorial"; volunteer: Volunteer }
	| { kind: "check"; volunteer: Volunteer }
	| { kind: "thanks"; volunteer: Volunteer; done: number; session: number };

export default function SecondLookPage() {
	const [stage, setStage] = useState<Stage>(() => (readVolunteerId() ? { kind: "loading" } : { kind: "join" }));

	// Ask the server about the saved volunteer and go to the step they reached. "Try again" bumps `attempt`.
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		const id = readVolunteerId();
		if (!id) return;
		let cancelled = false;
		void fetchVolunteer(id).then((res) => {
			if (cancelled) return;
			if (res.ok) {
				const { id: vid, nickname, tutorial_done } = res.data.volunteer;
				const volunteer = { id: vid, nickname, tutorial_done };
				setStage(tutorial_done ? { kind: "check", volunteer } : { kind: "learn", volunteer });
			} else if (res.status === 403 || res.status === 404) {
				// The saved volunteer belongs to another account or no longer exists: start fresh.
				clearVolunteerId();
				setStage({ kind: "join" });
			} else {
				setStage({ kind: "error", message: res.status === 0 ? "We could not reach the server. Check your connection and try again." : res.message });
			}
		});
		return () => { cancelled = true; };
	}, [attempt]);

	const tryAgain = () => {
		setStage(readVolunteerId() ? { kind: "loading" } : { kind: "join" });
		setAttempt((n) => n + 1);
	};

	const joined = (volunteer: Volunteer) => {
		saveVolunteerId(volunteer.id);
		setStage(volunteer.tutorial_done ? { kind: "check", volunteer } : { kind: "learn", volunteer });
	};

	const startOver = () => {
		clearVolunteerId();
		setStage({ kind: "join" });
	};

	const big = stage.kind === "join" || stage.kind === "loading" || stage.kind === "error";
	const step = stage.kind === "learn" ? 0 : stage.kind === "tutorial" ? 1 : stage.kind === "check" ? 2 : -1;

	return (
		<div className={home.page}>
			<main className={`${home.main} sl-main sl-main--big`} aria-labelledby="sl-title" data-testid="second-look-page">
				<div className={big ? home.heading : "sl-heading-small"}>
					<h1 id="sl-title">Second Look</h1>
					{big && <p>Help experts find the scans that need them, a few seconds at a time.</p>}
					{step >= 0 && (
						<ol className="sl-steps" aria-label="Your progress">
							{["Learn", "Practice", "Check"].map((name, i) => (
								<li key={name} className={i < step ? "is-done" : i === step ? "is-now" : ""} aria-current={i === step ? "step" : undefined}>
									<span className="sl-steps-num" aria-hidden="true">{i + 1}</span>{name}
								</li>
							))}
						</ol>
					)}
				</div>

				{stage.kind === "loading" && <p className="sl-page-note" role="status">Picking up where you left off…</p>}

				{stage.kind === "error" && (
					<p className="sl-banner sl-banner--error" role="alert">
						{stage.message} <button type="button" className="sl-link-btn" onClick={tryAgain}>Try again</button>
					</p>
				)}

				{stage.kind === "join" && <JoinStep onJoined={joined} notice={stage.notice} />}

				{stage.kind === "learn" && <LearnStep onDone={() => setStage({ kind: "tutorial", volunteer: stage.volunteer })} />}

				{stage.kind === "tutorial" && (
					<TutorialStep
						volunteer={stage.volunteer}
						onDone={() => setStage({ kind: "check", volunteer: { ...stage.volunteer, tutorial_done: true } })}
					/>
				)}

				{stage.kind === "check" && (
					<CheckLoop
						volunteer={stage.volunteer}
						onSwitch={startOver}
						onLost={(why) => {
							if (why === "tutorial") {
								setStage({ kind: "learn", volunteer: { ...stage.volunteer, tutorial_done: false } });
							} else {
								clearVolunteerId();
								setStage({ kind: "join", notice: "We could not find your volunteer record, so please join again. It only takes a nickname." });
							}
						}}
						onFinish={(done, session) => setStage({ kind: "thanks", volunteer: stage.volunteer, done, session })}
					/>
				)}

				{stage.kind === "thanks" && (
					<section className="sl-card sl-thanks" aria-labelledby="sl-thanks-title" data-testid="thanks">
						<h2 id="sl-thanks-title" className="sl-h2">Thank you, {stage.volunteer.nickname}</h2>
						<p className="sl-thanks-count">
							<strong>{plural(stage.done, "check")}</strong> done
							{stage.session > 0 && stage.session !== stage.done ? `, ${stage.session.toLocaleString()} of them just now` : ""}.
						</p>
						<p className="sl-lead">An expert looks at every case you flagged before anything changes.</p>
						<ThanksMilestones volunteerId={stage.volunteer.id} done={stage.done} session={stage.session} />
						<div className="sl-row">
							<button type="button" className="sl-btn sl-btn--primary" onClick={() => setStage({ kind: "check", volunteer: stage.volunteer })}>
								Keep checking
							</button>
							<Link className="sl-btn" to="/second-look/hours">See my hours</Link>
							<button type="button" className="sl-btn" onClick={startOver}>Join as someone new</button>
						</div>
					</section>
				)}
			</main>
		</div>
	);
}

/** The milestones on the thank-you screen, from the hours record. If it cannot be loaded, the screen simply goes without. */
function ThanksMilestones({ volunteerId, done, session }: { volunteerId: string; done: number; session: number }) {
	const [milestones, setMilestones] = useState<Milestone[] | null>(null);
	useEffect(() => {
		let cancelled = false;
		void fetchHours(volunteerId).then((res) => {
			if (!cancelled && res.ok) setMilestones(res.data.record.milestones);
		});
		return () => { cancelled = true; };
	}, [volunteerId]);
	if (!milestones) return null;
	return <Milestones milestones={milestones} done={done} justReached={reachedThisSession(milestones, done, session)} />;
}
