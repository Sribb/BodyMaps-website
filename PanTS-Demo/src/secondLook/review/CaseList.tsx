import { Link } from "react-router-dom";
import { type AnswerCounts, type ReviewCase, type ReviewItem, type Tap, imageSrc } from "../api";
import { barWidth, percent, plural } from "../format";

// The manager's ranked list: one card per case, most worrying first, with each structure's votes and the spots
// volunteers tapped drawn on its pictures. Flagged cases open with their details showing.

const sumAnswers = (items: ReviewItem[]): AnswerCounts =>
	items.reduce((s, i) => ({ right: s.right + i.answers.right, too_much: s.too_much + i.answers.too_much, too_little: s.too_little + i.answers.too_little }), { right: 0, too_much: 0, too_little: 0 });

// The server gives no concern until someone whose votes count (weight above 0, earned on known-answer checks) has answered.
const NO_SCORE = "No score yet";

const byConcern = (a: { concern: number | null }, b: { concern: number | null }) => (b.concern ?? -1) - (a.concern ?? -1);

export function ConcernBar({ concern, threshold, label, waiting = false }: {
	concern: number | null;
	threshold: number;
	label: string;
	/** Too few votes to be flagged yet: the bar stays gray however high it is, so it never reads as a flag. */
	waiting?: boolean;
}) {
	const value = percent(concern);
	return (
		<div className="sl-concern">
			<div
				className={`sl-concern-track ${waiting ? "is-waiting" : concern !== null && concern >= threshold ? "is-high" : ""}`}
				role="meter"
				aria-label={label}
				aria-valuemin={0}
				aria-valuemax={100}
				aria-valuenow={concern === null ? undefined : Math.round(barWidth(concern))}
				aria-valuetext={value ?? NO_SCORE}
			>
				<div className="sl-concern-fill" style={{ width: `${barWidth(concern)}%` }} />
				<span className="sl-concern-line" style={{ left: `${barWidth(threshold)}%` }} aria-hidden="true" />
			</div>
			<span className="sl-concern-value">{value ?? NO_SCORE}</span>
		</div>
	);
}

export function AnswerChips({ answers }: { answers: AnswerCounts }) {
	return (
		<ul className="sl-chips" aria-label="Answers">
			<li className="sl-chip sl-chip--right">{answers.right} looks right</li>
			<li className="sl-chip sl-chip--too_much">{answers.too_much} covers too much</li>
			<li className="sl-chip sl-chip--too_little">{answers.too_little} misses part</li>
		</ul>
	);
}

/** One picture with the tapped spots on it as dots. */
export function Thumb({ url, label, taps }: { url: string; label: string; taps: Tap[] }) {
	return (
		<figure className="sl-thumb">
			<span className="sl-thumb-frame">
				<img src={imageSrc(url)} alt={`${label}${taps.length ? `, ${plural(taps.length, "tapped spot")} marked` : ""}`} loading="lazy" />
				{taps.map((t, i) => (
					<span key={i} className="sl-dot" aria-hidden="true" data-testid="tap-dot" style={{ left: `${t.x * 100}%`, top: `${t.y * 100}%` }} />
				))}
			</span>
		</figure>
	);
}

function ItemRow({ item, threshold, minVotes }: { item: ReviewItem; threshold: number; minVotes: number }) {
	return (
		<li className="sl-ritem" data-testid="review-item">
			<div className="sl-ritem-head">
				<strong>{item.structure_label}</strong>
				{item.flagged && <span className="sl-badge sl-badge--flag">Flagged</span>}
				<span className="sl-muted">{plural(item.votes, "vote")}{item.votes < minVotes ? `, needs ${minVotes} to be flagged` : ""}</span>
			</div>
			<ConcernBar concern={item.concern} threshold={threshold} waiting={item.votes < minVotes} label={`Concern for the ${item.structure_label.toLowerCase()}`} />
			<AnswerChips answers={item.answers} />
			<div className="sl-thumbs">
				{item.image_urls.map((url, k) => (
					<Thumb key={k} url={url} label={`${item.structure_label}, picture ${k + 1}`} taps={item.taps.filter((t) => t.image_index === k)} />
				))}
			</div>
		</li>
	);
}

export default function CaseList({ cases, items, threshold, minVotes }: { cases: ReviewCase[]; items: ReviewItem[]; threshold: number; minVotes: number }) {
	if (cases.length === 0) return <p className="sl-page-note">No cases have been checked yet. They will appear here as volunteers answer.</p>;
	const ranked = [...cases].sort(byConcern);
	return (
		<ol className="sl-cases" aria-label="Cases, most concern first">
			{ranked.map((c) => {
				const own = items.filter((i) => i.case_number === c.case_number && !i.is_gold).sort(byConcern);
				const answers = sumAnswers(own);
				const waiting = !own.some((i) => i.votes >= minVotes);
				return (
					<li key={c.case_number} className={`sl-case ${c.flagged ? "sl-case--flagged" : ""}`} data-testid="review-case">
						<div className="sl-case-head">
							<div className="sl-case-title">
								<h3>Case {c.case_number}</h3>
								<span className="sl-mono">{c.case_id}</span>
							</div>
							<div className="sl-case-badges">
								{c.flagged && <span className="sl-badge sl-badge--flag">Flagged</span>}
								{!c.flagged && waiting && <span className="sl-badge sl-badge--muted">Waiting for votes</span>}
								{c.handed_out
									? <span className="sl-badge sl-badge--sent">Sent to an expert</span>
									: c.flagged ? <span className="sl-badge sl-badge--wait">Not sent yet</span> : null}
								<Link className="sl-btn sl-btn--small" to={`/case/${c.case_number}`}>Open in viewer</Link>
							</div>
						</div>
						<p className="sl-case-structures">{c.structures.join(", ")}</p>
						<ConcernBar concern={c.concern} threshold={threshold} waiting={waiting} label={`Concern for case ${c.case_number}`} />
						<AnswerChips answers={answers} />
						{own.length > 0 ? (
							<details className="sl-case-more" open={c.flagged}>
								<summary>Outlines and tapped spots ({own.length})</summary>
								<ul className="sl-ritems">
									{own.map((i) => <ItemRow key={i.id} item={i} threshold={threshold} minVotes={minVotes} />)}
								</ul>
							</details>
						) : (
							<p className="sl-muted">No volunteer answers to show for this case yet.</p>
						)}
					</li>
				);
			})}
		</ol>
	);
}
