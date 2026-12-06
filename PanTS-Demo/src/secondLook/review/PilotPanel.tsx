import type { PilotReport } from "../api";
import { percent, plural } from "../format";

// The pilot's scorecard. It can only exist because we broke some outlines on purpose and know which: it grades the
// crowd's flags against those planted answers. The panel says so in words, so nobody reads it as a measure on real
// cases.

export default function PilotPanel({ report, error }: { report: PilotReport | null; error: string | null }) {
	const correct = report ? Math.max(0, report.items_evaluated - report.broken_items) : 0;
	return (
		<section className="sl-card sl-pilot" aria-labelledby="sl-pilot-title" data-testid="pilot-panel">
			<span className="sl-eyebrow">Evaluation, using the planted answers</span>
			<h2 id="sl-pilot-title" className="sl-h2">Pilot results</h2>
			<p className="sl-muted sl-pilot-note">
				For this test we broke some outlines on purpose, so we know which ones are wrong. These numbers grade the
				volunteers' combined flags against those planted answers. On real scans nobody knows the answers in advance,
				which is why this panel only works for a test like this one.
			</p>
			{error && <p className="sl-banner sl-banner--error" role="alert">The pilot results could not load. {error}</p>}
			{!error && !report && <p className="sl-page-note" role="status">Loading the pilot results…</p>}
			{report && (
				<dl className="sl-metrics">
					<div className="sl-metric">
						<dt>Planted mistakes caught</dt>
						<dd><strong>{percent(report.catch_rate) ?? "None yet"}</strong><span>{report.caught} of {plural(report.broken_items, "broken outline")}</span></dd>
					</div>
					<div className="sl-metric">
						<dt>Good outlines wrongly flagged</dt>
						<dd><strong>{percent(report.false_flag_rate) ?? "None yet"}</strong><span>{report.false_flags} of {plural(correct, "good outline")}</span></dd>
					</div>
					<div className="sl-metric">
						<dt>Typical time per check</dt>
						<dd>
							<strong>{report.median_seconds_per_check === null ? "None yet" : `${report.median_seconds_per_check.toFixed(1)} s`}</strong>
							<span>the median, in seconds</span>
						</dd>
					</div>
					<div className="sl-metric">
						<dt>Cases an expert opens</dt>
						<dd><strong>{percent(report.expert_open_share) ?? "None yet"}</strong><span>{report.cases_flagged} of {plural(report.cases_total, "case")}</span></dd>
					</div>
				</dl>
			)}
		</section>
	);
}
