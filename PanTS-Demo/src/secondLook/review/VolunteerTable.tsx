import type { CareRecord, ReviewVolunteer } from "../api";
import { percent, plural } from "../format";

// Each volunteer's record. Accuracy comes only from the hidden known-answer checks, and it sets how much that
// volunteer's votes count. Care (services/second_look_care.py) is the share of answers that look careful, from how
// they were given; it only flags someone to look at and never changes the vote weight.

/** Below this share of careful-looking answers, the care figure is marked for a closer look. */
const LOW_CARE = 0.7;

function careDetail(care: CareRecord): string {
	const parts = [];
	if (care.too_fast) parts.push(`${care.too_fast} too fast`);
	if (care.unlooked) parts.push(`${care.unlooked} never on the pictures`);
	if (care.in_streaks) parts.push(`${plural(care.in_streaks, "answer")} in a run`);
	return parts.join(", ");
}

export default function VolunteerTable({ volunteers }: { volunteers: ReviewVolunteer[] }) {
	const sorted = [...volunteers].sort((a, b) => b.checks_done - a.checks_done || a.nickname.localeCompare(b.nickname));
	return (
		<section className="sl-card" aria-labelledby="sl-vol-title">
			<h2 id="sl-vol-title" className="sl-h2">Volunteers</h2>
			<p className="sl-muted">
				About 1 in 5 checks has a known answer. A volunteer's accuracy comes from those, and their vote weight sets how
				much their answers count. Everyone starts at a weight of zero until they have answered some known checks. Care is
				the share of answers that look careful: not under 1.5 seconds, not a quick click that never went over the
				pictures, and not inside an unlikely run of one answer. It flags people to look at and doesn't change the weight.
			</p>
			{sorted.length === 0 ? (
				<p className="sl-page-note">No one has joined yet.</p>
			) : (
				<div className="sl-table-wrap">
					<table className="sl-table">
						<thead>
							<tr>
								<th scope="col">Nickname</th>
								<th scope="col" className="sl-num">Checks</th>
								<th scope="col" className="sl-num">Known-answer checks</th>
								<th scope="col" className="sl-num">Accuracy</th>
								<th scope="col" className="sl-num">Vote weight</th>
								<th scope="col" className="sl-num">Care</th>
							</tr>
						</thead>
						<tbody>
							{sorted.map((v) => (
								<tr key={v.id} data-testid="volunteer-row">
									<th scope="row">{v.nickname}</th>
									<td className="sl-num">{v.checks_done.toLocaleString()}</td>
									<td className="sl-num">{v.gold_answered.toLocaleString()}</td>
									<td className="sl-num">{percent(v.accuracy) ?? "Not yet"}</td>
									<td className="sl-num">
										<span className="sl-weight">
											<span className="sl-weight-bar" aria-hidden="true"><span style={{ width: `${Math.min(100, (v.weight / 3) * 100)}%` }} /></span>
											{v.weight.toFixed(2)}
										</span>
									</td>
									<td className="sl-num" data-testid="volunteer-care">
										<span className={v.care.care_share !== null && v.care.care_share < LOW_CARE ? "sl-care sl-care--low" : "sl-care"}>
											{percent(v.care.care_share) ?? "Not yet"}
										</span>
										{careDetail(v.care) && <span className="sl-care-detail">{careDetail(v.care)}</span>}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</section>
	);
}
