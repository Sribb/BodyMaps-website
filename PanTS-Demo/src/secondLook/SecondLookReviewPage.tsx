import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../contexts/authContext";
import { DEFAULT_PROJECT_ID, ownedProjects } from "../helpers/assignments";
import home from "../routes/Homepage/Homepage.module.css";
import { type Person, type PilotReport, type Review, fetchAssignees, fetchPilotReport, fetchReview } from "./api";
import { plural } from "./format";
import CaseList from "./review/CaseList";
import HandoffPanel from "./review/HandoffPanel";
import PilotPanel from "./review/PilotPanel";
import VolunteerTable from "./review/VolunteerTable";
import "./secondLook.css";

// /second-look/review, for the managers of the built-in project: what the volunteers found, which cases an expert
// still needs to open, and a button that sends those cases on as normal assignments. Hiding it from everyone else is
// presentation only; the server checks the role on every call.

function NoAccess() {
	return (
		<section className="sl-card sl-empty" data-testid="no-access">
			<h2 className="sl-h2">This page is for project managers</h2>
			<p>It shows what volunteers have found so far and lets a manager send cases to an expert. If you would like to help check outlines, you are very welcome to join.</p>
			<Link className="sl-btn sl-btn--primary" to="/second-look">Help check outlines</Link>
		</section>
	);
}

export default function SecondLookReviewPage() {
	const { user, loading } = useAuth();
	const isManager = useMemo(() => ownedProjects(user).some((p) => p.id === DEFAULT_PROJECT_ID), [user]);
	const [review, setReview] = useState<Review | null>(null);
	const [report, setReport] = useState<PilotReport | null>(null);
	const [people, setPeople] = useState<Person[]>([]);
	const [errors, setErrors] = useState<{ review?: string; report?: string; people?: string }>({});
	const [denied, setDenied] = useState(false);

	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		if (!isManager) return;
		let cancelled = false;
		void Promise.all([fetchReview(), fetchPilotReport(), fetchAssignees()]).then(([r, p, a]) => {
			if (cancelled) return;
			if (!r.ok && r.status === 403) return setDenied(true);
			setErrors({ review: r.ok ? undefined : r.message, report: p.ok ? undefined : p.message, people: a.ok ? undefined : a.message });
			if (r.ok) setReview(r.data);
			if (p.ok) setReport(p.data);
			if (a.ok) setPeople(a.data.people.filter((x) => x.annotator || x.manager));
		});
		return () => { cancelled = true; };
	}, [isManager, attempt]);
	const reload = useCallback(() => setAttempt((n) => n + 1), []);

	const summary = useMemo(() => {
		if (!review) return null;
		const flagged = review.cases.filter((c) => c.flagged);
		// Only cases with at least one finished check (enough votes) count, the same rule as the pilot report: a case
		// nobody has finished checking has not "looked right" to anyone yet.
		const counted = new Set(
			review.items.filter((i) => !i.is_gold && i.votes >= review.settings.min_votes).map((i) => i.case_number),
		);
		return {
			checks: review.volunteers.reduce((n, v) => n + v.checks_done, 0),
			volunteers: review.volunteers.length,
			flagged: flagged.length,
			total: counted.size,
			waiting: review.cases.filter((c) => !counted.has(c.case_number)).length,
			pending: flagged.filter((c) => !c.handed_out),
		};
	}, [review]);

	const showNoAccess = (!loading && !isManager) || denied;

	return (
		<div className={home.page}>
			<main className={`${home.main} sl-main sl-main--wide`} aria-labelledby="sl-review-title" data-testid="second-look-review">
				<div className={home.heading}>
					<span className={home.eyebrow}>Second Look</span>
					<h1 id="sl-review-title">What the volunteers found</h1>
					<p>Cases ranked by how worried the volunteers were, so an expert opens only the ones that need it.</p>
				</div>

				{loading && !isManager && <p className="sl-page-note" role="status">Loading…</p>}
				{showNoAccess && <NoAccess />}

				{isManager && !denied && (
					<>
						{errors.review && (
							<p className="sl-banner sl-banner--error" role="alert">
								The results could not load. {errors.review} <button type="button" className="sl-link-btn" onClick={reload}>Try again</button>
							</p>
						)}
						{!review && !errors.review && <p className="sl-page-note" role="status">Loading the results…</p>}

						{review && summary && (
							<>
								<section className="sl-headline" aria-label="At a glance" data-testid="headline">
									<div className="sl-tile">
										<strong>{summary.checks.toLocaleString()}</strong>
										<span>checks collected</span>
									</div>
									<div className="sl-tile">
										<strong>{summary.volunteers.toLocaleString()}</strong>
										<span>{summary.volunteers === 1 ? "volunteer" : "volunteers"}</span>
									</div>
									<div className="sl-tile sl-tile--hero" data-testid="expert-share">
										<span className="sl-tile-kicker">An expert only needs to open</span>
										<strong>{summary.flagged} of {plural(summary.total, "case")}</strong>
										<span>
											{summary.total === 0
												? "No case has enough votes yet."
												: summary.flagged === 0
													? "No case is flagged so far."
													: `The other ${plural(summary.total - summary.flagged, "case")} looked right to the volunteers.`}
											{summary.waiting > 0 &&
												` ${plural(summary.waiting, "more case")} ${summary.waiting === 1 ? "is" : "are"} still waiting for votes.`}
										</span>
									</div>
								</section>

								<HandoffPanel pending={summary.pending} people={people} peopleError={errors.people ?? null} onSent={reload} />

								<section aria-labelledby="sl-cases-title" className="sl-section">
									<div className="sl-section-head">
										<h2 id="sl-cases-title" className="sl-h2">Cases ranked by concern</h2>
										<p className="sl-muted">
											Concern is the weighted share of volunteers who said something is off. A case is flagged at{" "}
											{review.settings.min_votes} votes and {Math.round(review.settings.threshold * 100)}% concern, the line on each bar.
										</p>
									</div>
									<CaseList cases={review.cases} items={review.items} threshold={review.settings.threshold} minVotes={review.settings.min_votes} />
								</section>

								<details className="sl-more">
									<summary>Volunteers and pilot numbers</summary>
									<div className="sl-stack">
										<VolunteerTable volunteers={review.volunteers} />
										<PilotPanel report={report} error={errors.report ?? null} />
									</div>
								</details>
							</>
						)}
					</>
				)}
			</main>
		</div>
	);
}
