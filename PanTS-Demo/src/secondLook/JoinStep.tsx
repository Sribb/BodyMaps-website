import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { IconArrowRight } from "@tabler/icons-react";
import { type Volunteer, joinAsVolunteer } from "./api";

// Step 0, two short screens (2026-12-05, "one thing at once"): what Second Look is and the three steps, then a
// nickname. Nothing else about the volunteer is asked for or kept. Sent back here to join again (`notice`), they go
// straight to the nickname.

const MAX = 40;

const STEPS = [
	{ title: "Learn", text: "What each organ and each mistake looks like." },
	{ title: "Practice", text: "6 examples. You see the answer after each one." },
	{ title: "Check", text: "Is the computer's outline right? A few seconds each." },
];

export default function JoinStep({ onJoined, notice }: {
	onJoined: (volunteer: Volunteer) => void;
	/** Why they are here again, when the app sent them back to join. */
	notice?: string;
}) {
	const [screen, setScreen] = useState<"intro" | "name">(notice ? "name" : "intro");
	const inputId = useId();
	const hintId = useId();
	const input = useRef<HTMLInputElement>(null);
	const [nickname, setNickname] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	// The nickname screen starts with the cursor in the field (only after Get started, not on a fresh page load).
	const moved = useRef(false);
	useEffect(() => {
		if (screen === "name" && moved.current) input.current?.focus();
	}, [screen]);

	const submit = async (event: FormEvent) => {
		event.preventDefault();
		if (busy) return;
		const name = nickname.trim();
		if (!name) return setError("Type a nickname to start.");
		if (name.length > MAX) return setError(`Keep your nickname to ${MAX} characters or fewer.`);
		setBusy(true);
		setError(null);
		const res = await joinAsVolunteer(name);
		setBusy(false);
		if (!res.ok) return setError(res.message);
		onJoined(res.data.volunteer);
	};

	if (screen === "intro") {
		return (
			<section className="sl-card sl-intro sl-item" aria-labelledby="sl-why">
				<h2 id="sl-why" className="sl-h2 sl-h2--big">Why your help matters</h2>
				<p className="sl-lead">
					A computer outlines the organs on medical scans, and experts are short on time to check every outline. You take
					the first look, so they can spend their time where it is needed.
				</p>
				<ol className="sl-how">
					{STEPS.map((s, i) => (
						<li key={s.title}>
							<span className="sl-how-num" aria-hidden="true">{i + 1}</span>
							<span><strong>{s.title}</strong><span className="sl-muted">{s.text}</span></span>
						</li>
					))}
				</ol>
				<p className="sl-fine">You never change anything. Experts make every fix.</p>
				<div className="sl-next-row">
					<button type="button" className="sl-btn sl-btn--primary sl-btn--big" onClick={() => { moved.current = true; setScreen("name"); }}>
						Get started<IconArrowRight size={18} aria-hidden="true" />
					</button>
				</div>
			</section>
		);
	}

	return (
		<form className="sl-card sl-join-form sl-item" onSubmit={submit} noValidate aria-labelledby="sl-join-title">
			<h2 id="sl-join-title" className="sl-h2 sl-h2--big">Pick a nickname</h2>
			{notice && <p className="sl-banner sl-banner--info" role="status">{notice}</p>}
			<label htmlFor={inputId} className="sl-visually-hidden">Choose a nickname</label>
			<input
				ref={input}
				id={inputId}
				className="sl-input"
				value={nickname}
				maxLength={MAX}
				autoComplete="nickname"
				aria-describedby={hintId}
				aria-invalid={error ? true : undefined}
				onChange={(e) => { setNickname(e.target.value); if (error) setError(null); }}
				placeholder="For example, Blue Heron"
			/>
			<p id={hintId} className="sl-hint">
				Not your full name. We keep your nickname, your answers, how long each took and a short summary of how your
				pointer moved.
			</p>
			{error && <p className="sl-banner sl-banner--error" role="alert">{error}</p>}
			<div className="sl-next-row">
				<button type="submit" className="sl-btn sl-btn--primary sl-btn--big" aria-disabled={busy || undefined}>
					{busy ? "Joining…" : "Start learning"}
				</button>
			</div>
		</form>
	);
}
