import { useEffect, useState } from "react";
import { Link, useHref } from "react-router-dom";
import { IconPrinter, IconShieldCheck } from "@tabler/icons-react";
import home from "../routes/Homepage/Homepage.module.css";
import Milestones from "./Milestones";
import { type HoursRecord, fetchHours } from "./api";
import { barWidth, dateRange, decimalHours, duration, percent, plural } from "./format";
import { clearVolunteerId, readVolunteerId } from "./storage";
import "./secondLook.css";

// /second-look/hours, the volunteer's own record: time spent on checks, what the checks did, milestones, and a page to
// print for school service hours. Hours are confirmed only once the hidden test checks show careful work (the server
// decides; see services/second_look_hours.py). The real name on the printout is typed here and kept only in this
// page's memory: it is never saved or sent to the server, which knows volunteers by nickname only.

type State =
	| { kind: "none" }
	| { kind: "loading" }
	| { kind: "error"; message: string }
	| { kind: "ready"; record: HoursRecord };

export default function SecondLookHoursPage() {
	const [state, setState] = useState<State>(() => (readVolunteerId() ? { kind: "loading" } : { kind: "none" }));
	const [attempt, setAttempt] = useState(0);

	useEffect(() => {
		const id = readVolunteerId();
		if (!id) return;
		let cancelled = false;
		void fetchHours(id).then((res) => {
			if (cancelled) return;
			if (res.ok) setState({ kind: "ready", record: res.data.record });
			else if (res.status === 403 || res.status === 404) {
				clearVolunteerId();
				setState({ kind: "none" });
			} else setState({ kind: "error", message: res.status === 0 ? "We could not reach the server. Check your connection and try again." : res.message });
		});
		return () => { cancelled = true; };
	}, [attempt]);

	return (
		<div className={home.page}>
			<main className={`${home.main} sl-main`} aria-labelledby="sl-hours-title" data-testid="hours-page">
				<div className="sl-heading-small">
					<span className={home.eyebrow}>Second Look</span>
					<h1 id="sl-hours-title">Your volunteer hours</h1>
				</div>

				{state.kind === "loading" && <p className="sl-page-note" role="status">Adding up your hours…</p>}

				{state.kind === "error" && (
					<p className="sl-banner sl-banner--error" role="alert">
						{state.message}{" "}
						<button type="button" className="sl-link-btn" onClick={() => { setState({ kind: "loading" }); setAttempt((n) => n + 1); }}>Try again</button>
					</p>
				)}

				{state.kind === "none" && (
					<section className="sl-card sl-empty" data-testid="hours-join">
						<p>Your hours are kept under the nickname you check with. Join Second Look on this browser first, then your hours show up here.</p>
						<Link className="sl-btn sl-btn--primary" to="/second-look">Go to Second Look</Link>
					</section>
				)}

				{state.kind === "ready" && <Record record={state.record} />}
			</main>
		</div>
	);
}

function Record({ record }: { record: HoursRecord }) {
	const { bar, impact } = record;
	const testShare = percent(record.gold_share);
	return (
		<div className="sl-stack">
			<section className="sl-headline sl-hours-tiles" aria-label="Your numbers">
				<div className="sl-tile sl-tile--hero">
					<span className="sl-tile-kicker">Hours credited</span>
					<strong data-testid="hours-time">{duration(record.counted_ms)}</strong>
					<span>{decimalHours(record.hours)} for {record.volunteer.nickname}</span>
				</div>
				<div className="sl-tile">
					<strong>{record.checks_done.toLocaleString()}</strong>
					<span>{record.checks_done === 1 ? "check done" : "checks done"}</span>
				</div>
				<div className="sl-tile">
					<strong>{record.gold_answered ? `${record.gold_correct} of ${record.gold_answered}` : "None yet"}</strong>
					<span>hidden test checks right</span>
				</div>
			</section>

			<Status record={record} />
			<CareNote record={record} />

			<section className="sl-card" aria-labelledby="sl-impact-title" data-testid="impact">
				<h2 id="sl-impact-title" className="sl-h2">What your checks did</h2>
				<dl className="sl-metrics sl-metrics--three">
					<div className="sl-metric">
						<dt>Cases you looked at</dt>
						<dd><strong>{impact.cases_checked.toLocaleString()}</strong></dd>
					</div>
					<div className="sl-metric">
						<dt>Problems you spotted that others confirmed</dt>
						<dd><strong>{impact.problems_confirmed.toLocaleString()}</strong><span>An expert will look at these.</span></dd>
					</div>
					<div className="sl-metric">
						<dt>Cases already sent to an expert</dt>
						<dd><strong>{impact.cases_sent_to_expert.toLocaleString()}</strong><span>From the problems you spotted.</span></dd>
					</div>
				</dl>
			</section>

			<section className="sl-card" aria-labelledby="sl-milestones-title">
				<h2 id="sl-milestones-title" className="sl-h2">Milestones</h2>
				<Milestones milestones={record.milestones} done={record.checks_done} />
			</section>

			{record.unlocked && record.code ? <PrintRecord record={record} code={record.code} testShare={testShare} /> : null}

			<p className="sl-fine">
				Hours follow the work, not the clock: each check you answer with care earns {seconds(record.standard_seconds)}, the
				median time careful volunteers take. Checks answered in under {seconds(record.fast_seconds)} earn nothing. The guide
				and the practice examples aren't counted. About 1 check in {bar.gold_every} is a hidden test with a known answer.
			</p>
			<div className="sl-row">
				<Link className="sl-btn sl-btn--primary" to="/second-look">Back to checking</Link>
			</div>
		</div>
	);
}

/** "3.6 seconds", "1.5 seconds", "5 seconds". */
const seconds = (n: number) => `${Number.isInteger(n) ? n : n.toFixed(1)} ${n === 1 ? "second" : "seconds"}`;

/** How carefully the volunteer's checks looked, and what to change when some were too fast. */
function CareNote({ record }: { record: HoursRecord }) {
	const { care } = record;
	if (!care.checks) return null;
	return (
		<p className="sl-banner sl-banner--info" data-testid="hours-care">
			<span>
				<strong>{percent(care.care_share)} of your checks looked careful.</strong>{" "}
				{record.rushed_checks
					? `${plural(record.rushed_checks, "check")} took under ${seconds(record.fast_seconds)}, so ${record.rushed_checks === 1 ? "it doesn't" : "they don't"} count toward your hours. Take a moment to look at all three pictures before you answer.`
					: "Every check you answered counts toward your hours."}
			</span>
		</p>
	);
}

function Status({ record }: { record: HoursRecord }) {
	const { bar } = record;
	const need = percent(bar.min_share);
	if (record.unlocked) {
		return (
			<p className="sl-banner sl-hours-status" data-testid="hours-status">
				<IconShieldCheck size={20} aria-hidden="true" />
				<span>
					<strong>Your hours are confirmed.</strong> You got {record.gold_correct} of {record.gold_answered} hidden test checks
					right ({percent(record.gold_share)}), which shows you check carefully. You can print your record below.
				</span>
			</p>
		);
	}
	const tooFew = record.gold_answered < bar.min_gold;
	return (
		<section className="sl-card sl-hours-locked" aria-labelledby="sl-locked-title" data-testid="hours-status">
			<h2 id="sl-locked-title" className="sl-h2">Your hours aren't confirmed yet</h2>
			{tooFew ? (
				<>
					<p className="sl-lead">
						About 1 check in {bar.gold_every} is a hidden test with a known answer. Once you've answered {bar.min_gold} of
						them and at least {need} are right, your hours are confirmed and you can print your record.
					</p>
					<div className="sl-progress" role="img" aria-label={`${record.gold_answered} of ${bar.min_gold} test checks answered`}>
						<span style={{ width: `${barWidth(record.gold_answered / bar.min_gold)}%` }} />
					</div>
					<p className="sl-hint">{record.gold_answered} of {bar.min_gold} test checks answered so far.</p>
				</>
			) : (
				<p className="sl-lead">
					You got {record.gold_correct} of {record.gold_answered} hidden test checks right ({percent(record.gold_share)}).
					Hours are confirmed at {need} or more. Take your time on each check and open the Guide when you're not sure.
					Your record unlocks as soon as you're back at {need}.
				</p>
			)}
			<p className="sl-hint">Your time still adds up while you work toward it: it shows above and counts once you're confirmed.</p>
		</section>
	);
}

function PrintRecord({ record, code, testShare }: { record: HoursRecord; code: string; testShare: string | null }) {
	const [name, setName] = useState("");
	const verifyPath = useHref("/second-look/verify");
	const verifyUrl = `${window.location.origin}${verifyPath}`;
	const dates = dateRange(record.first_check_on, record.last_check_on);
	const today = new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
	return (
		<section className="sl-card" aria-labelledby="sl-print-title" data-testid="print">
			<h2 id="sl-print-title" className="sl-h2">Print your record</h2>
			<p className="sl-lead">
				For school service hours. Type your full name for the printout. It only goes on the paper: it isn't saved or sent
				anywhere.
			</p>
			<div className="sl-print-row">
				<label className="sl-field">
					<span className="sl-label">Your full name</span>
					<input className="sl-input" value={name} maxLength={80} autoComplete="name" onChange={(e) => setName(e.target.value)} />
				</label>
				<button type="button" className="sl-btn sl-btn--primary" onClick={() => window.print()}>
					<IconPrinter size={18} aria-hidden="true" />Print
				</button>
			</div>

			<article className="sl-record" aria-label="Volunteer service record" data-testid="record">
				<p className="sl-record-kicker">BodyMaps · Second Look citizen science</p>
				<h3 className="sl-record-title">Volunteer service record</h3>
				<dl className="sl-record-list">
					<div><dt>Volunteer</dt><dd>{name.trim() || <span className="sl-record-blank" aria-label="blank" />}</dd></div>
					<div><dt>Nickname on Second Look</dt><dd>{record.volunteer.nickname}</dd></div>
					<div><dt>Time volunteered</dt><dd>{duration(record.counted_ms)} ({decimalHours(record.hours)})</dd></div>
					<div><dt>Checks completed</dt><dd>{record.checks_done.toLocaleString()}</dd></div>
					{dates && <div><dt>Dates</dt><dd>{dates}</dd></div>}
					<div><dt>Hidden test checks right</dt><dd>{record.gold_correct} of {record.gold_answered}{testShare ? ` (${testShare})` : ""}</dd></div>
					<div><dt>Printed on</dt><dd>{today}</dd></div>
				</dl>
				<p>
					<strong>The work:</strong> checking AI-drawn outlines of organs on public, de-identified CT scans and flagging the
					ones that look wrong, after a short training. Flagged scans go to an expert, who decides what to change.
				</p>
				<p>
					<strong>How time is counted:</strong> each check answered with care earns {seconds(record.standard_seconds)}, the
					median time careful volunteers take, and checks answered in under {seconds(record.fast_seconds)} earn nothing.
					Hours count only while at least{" "}
					{percent(record.bar.min_share)} of the volunteer's answers on hidden test checks are right.
				</p>
				<p className="sl-record-verify">
					To check this record, go to <strong>{verifyUrl}</strong> and enter the code{" "}
					<strong className="sl-record-code" data-testid="record-code">{code}</strong>.
				</p>
			</article>
		</section>
	);
}
