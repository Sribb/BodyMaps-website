import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { IconAlertTriangle, IconShieldCheck } from "@tabler/icons-react";
import home from "../routes/Homepage/Homepage.module.css";
import { type VerifiedRecord, verifyRecord } from "./api";
import { dateRange, decimalHours, duration, percent } from "./format";
import "./secondLook.css";

// /second-look/verify, public: a school counselor types the code from a printed Second Look hours record and sees the
// record as it is now. No account is needed and nothing about the volunteer beyond the record is shown. A link with
// ?code= fills the code in and checks it straight away.

type Result =
	| { kind: "idle" }
	| { kind: "checking" }
	| { kind: "found"; record: VerifiedRecord }
	| { kind: "missing" }
	| { kind: "error"; message: string };

export default function SecondLookVerifyPage() {
	const [params] = useSearchParams();
	const [code, setCode] = useState(() => params.get("code") ?? "");
	const [result, setResult] = useState<Result>({ kind: "idle" });
	const latest = useRef(0);

	const check = useCallback(async (typed: string) => {
		if (!typed.trim()) {
			setResult({ kind: "error", message: "Type the code from the bottom of the record." });
			return;
		}
		const ticket = ++latest.current;
		setResult({ kind: "checking" });
		const res = await verifyRecord(typed);
		if (ticket !== latest.current) return;
		if (res.ok) setResult({ kind: "found", record: res.data.record });
		else if (res.status === 404) setResult({ kind: "missing" });
		else setResult({ kind: "error", message: res.status === 0 ? "We could not reach the server. Check your connection and try again." : res.message });
	}, []);

	// A link that carries the code checks it on arrival.
	const initial = useRef(params.get("code"));
	useEffect(() => {
		if (initial.current) void check(initial.current);
	}, [check]);

	const submit = (e: FormEvent) => {
		e.preventDefault();
		void check(code);
	};

	return (
		<div className={home.page}>
			<main className={`${home.main} sl-main sl-verify`} aria-labelledby="sl-verify-title" data-testid="verify-page">
				<div className={home.heading}>
					<span className={home.eyebrow}>Second Look</span>
					<h1 id="sl-verify-title">Check a volunteer hours record</h1>
					<p>Second Look volunteers check AI-drawn organ outlines on public CT scans, and can print a record of their hours.</p>
				</div>

				<form className="sl-card sl-verify-form" onSubmit={submit}>
					<label className="sl-field">
						<span className="sl-label">Code from the bottom of the record</span>
						<input
							className="sl-input sl-code-input"
							value={code}
							onChange={(e) => setCode(e.target.value)}
							placeholder="ABCD-EFGH-JKLM"
							autoComplete="off"
							spellCheck={false}
							maxLength={64}
						/>
					</label>
					<button type="submit" className="sl-btn sl-btn--primary" aria-disabled={result.kind === "checking"}>
						{result.kind === "checking" ? "Checking…" : "Check"}
					</button>
				</form>

				<div aria-live="polite">
					{result.kind === "missing" && (
						<p className="sl-banner sl-banner--error" data-testid="verify-missing">
							No record matches this code. Check it for typos: codes never use the numbers 0 or 1 or the letters I or O.
						</p>
					)}
					{result.kind === "error" && <p className="sl-banner sl-banner--error" role="alert">{result.message}</p>}
					{result.kind === "found" && <Found record={result.record} />}
				</div>
			</main>
		</div>
	);
}

function Found({ record }: { record: VerifiedRecord }) {
	const dates = dateRange(record.first_check_on, record.last_check_on);
	return (
		<section className="sl-card sl-verified" data-testid="verify-found" aria-labelledby="sl-verified-title">
			{record.unlocked ? (
				<p className="sl-banner sl-hours-status" id="sl-verified-title">
					<IconShieldCheck size={20} aria-hidden="true" />
					<span><strong>This record is real and its hours are confirmed.</strong></span>
				</p>
			) : (
				<p className="sl-banner sl-banner--warn sl-hours-status" id="sl-verified-title">
					<IconAlertTriangle size={20} aria-hidden="true" />
					<span>
						<strong>This code is real, but the hours aren't confirmed right now.</strong> Fewer than {percent(record.bar.min_share)}{" "}
						of this volunteer's answers on the hidden test checks are right, so the time below doesn't count until that
						improves.
					</span>
				</p>
			)}
			<dl className="sl-record-list">
				<div><dt>Code</dt><dd className="sl-record-code">{record.code}</dd></div>
				<div><dt>Nickname on Second Look</dt><dd>{record.nickname}</dd></div>
				<div><dt>Time volunteered</dt><dd>{duration(record.counted_ms)} ({decimalHours(record.hours)})</dd></div>
				<div><dt>Checks completed</dt><dd>{record.checks_done.toLocaleString()}{record.rushed_checks ? ` (${record.credited_checks.toLocaleString()} count toward hours)` : ""}</dd></div>
				{dates && <div><dt>Dates</dt><dd>{dates}</dd></div>}
			</dl>
			<p className="sl-fine">
				These are the numbers as of right now. If the volunteer kept checking after they printed the record, they can be
				higher than the printout. Each check answered with care earns {record.standard_seconds} seconds, the median time
				careful volunteers take, and checks answered in under {record.fast_seconds} seconds earn nothing.
			</p>
		</section>
	);
}
