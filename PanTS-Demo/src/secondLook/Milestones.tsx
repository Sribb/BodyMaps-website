import { IconLock, IconMedal } from "@tabler/icons-react";
import type { Milestone } from "./api";
import { plural } from "./format";

// The check-count milestones (10, 50 and 100 checks; the server decides which). Shown on the hours page and on the
// thank-you screen, where `justReached` names the ones this session crossed.

export default function Milestones({ milestones, done, justReached = [] }: {
	milestones: Milestone[];
	done: number;
	justReached?: number[];
}) {
	if (!milestones.length) return null;
	return (
		<ol className="sl-milestones" aria-label="Milestones" data-testid="milestones">
			{milestones.map((m) => {
				const fresh = justReached.includes(m.checks);
				return (
					<li key={m.checks} className={`sl-milestone${m.reached ? " is-reached" : ""}${fresh ? " is-fresh" : ""}`}>
						{m.reached ? <IconMedal size={22} aria-hidden="true" /> : <IconLock size={20} aria-hidden="true" />}
						<span className="sl-milestone-text">
							<strong>{plural(m.checks, "check")}</strong>
							<span>{fresh ? "Reached just now!" : m.reached ? "Reached" : `${plural(m.checks - done, "check")} to go`}</span>
						</span>
					</li>
				);
			})}
		</ol>
	);
}

/** The milestones a session of `session` checks crossed, ending at `done` in total. */
export const reachedThisSession = (milestones: Milestone[], done: number, session: number) =>
	milestones.filter((m) => m.reached && m.checks > done - session).map((m) => m.checks);
