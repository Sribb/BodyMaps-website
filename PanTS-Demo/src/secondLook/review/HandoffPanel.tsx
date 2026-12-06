import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { type Person, type ReviewCase, handOff } from "../api";
import { whoLabel } from "../../helpers/assignments";
import { plural } from "../format";

// Sends the flagged cases to one expert as normal assignments. Each case arrives in that person's Assignments tab,
// already marked flagged, with the crowd's votes in its note.

export default function HandoffPanel({ pending, people, peopleError, onSent }: {
	/** Flagged cases that have not been sent to anyone yet. */
	pending: ReviewCase[];
	people: Person[];
	peopleError: string | null;
	onSent: () => void;
}) {
	const selectId = useId();
	const [assignee, setAssignee] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [sent, setSent] = useState<{ count: number; name: string } | null>(null);
	const person = people.find((p) => p.id === assignee);
	const name = person ? whoLabel(person) : null;
	const n = pending.length;

	const send = async () => {
		if (busy || !person || n === 0) return;
		setBusy(true);
		setError(null);
		setSent(null);
		const res = await handOff(person.id, pending.map((c) => c.case_number));
		setBusy(false);
		if (!res.ok) return setError(res.message);
		setSent({ count: res.data.created.length, name: whoLabel(person) });
		onSent();
	};

	const blocked = busy || !person || n === 0;
	return (
		<section className="sl-card sl-handoff" aria-labelledby="sl-handoff-title" data-testid="handoff">
			<h2 id="sl-handoff-title" className="sl-h2">Send flagged cases to an expert</h2>
			<p className="sl-muted">Each one becomes a normal assignment in that person's Assignments tab, with the votes in its note.</p>
			{peopleError && <p className="sl-banner sl-banner--error" role="alert">The list of people could not load. {peopleError}</p>}
			<div className="sl-handoff-row">
				<label className="sl-field" htmlFor={selectId}>
					<span className="sl-label">Who should review them?</span>
					<select id={selectId} className="sl-input" value={assignee} onChange={(e) => { setAssignee(e.target.value); setSent(null); }}>
						<option value="">Choose a person</option>
						{people.map((p) => <option key={p.id} value={p.id}>{whoLabel(p)}{p.name && p.email ? ` (${p.email})` : ""}</option>)}
					</select>
				</label>
				<button type="button" className="sl-btn sl-btn--primary" aria-disabled={blocked || undefined} onClick={() => void send()} data-testid="handoff-send">
					{busy ? "Sending…" : n === 0 ? "No flagged cases to send" : `Send ${plural(n, "flagged case")}${name ? ` to ${name}` : ""}`}
				</button>
			</div>
			{n === 0 && !sent && <p className="sl-hint">There are no flagged cases waiting to be sent.</p>}
			{n > 0 && !person && <p className="sl-hint">Choose who should review them first.</p>}
			{error && <p className="sl-banner sl-banner--error" role="alert">{error}</p>}
			{sent && sent.count === 0 && (
				<p className="sl-banner sl-banner--info" role="status">
					Those cases had already been sent to an expert, so nothing new was sent.
				</p>
			)}
			{sent && sent.count > 0 && (
				<p className="sl-banner" role="status">
					Sent {plural(sent.count, "case")} to {sent.name}. They will find {sent.count === 1 ? "it" : "them"} in their
					Assignments tab. <Link to="/assignments" className="sl-link">Open Assignments</Link>
				</p>
			)}
		</section>
	);
}
