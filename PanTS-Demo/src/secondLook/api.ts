import type { PointerSummary } from "./pointerCare";
import { type ApiResult, type Person, call, fetchPeople } from "../helpers/assignments";
import { API_BASE } from "../helpers/constants";

// Second Look: volunteers answer one quick question about an AI outline ("Is this outline right?"), their votes are
// combined by each volunteer's accuracy on hidden known-answer checks, and a manager hands the worrying cases to an
// expert. Every shape here follows the build contract in SPEC.md section 7; the server is the only source of truth for
// scores, flags and the plain explanations.

export type Answer = "right" | "too_much" | "too_little";

/** The three answers in button order, with the key that picks each one. */
export const ANSWERS: { value: Answer; label: string; key: string }[] = [
	{ value: "right", label: "Looks right", key: "1" },
	{ value: "too_much", label: "Covers too much", key: "2" },
	{ value: "too_little", label: "Misses part", key: "3" },
];

/** A spot a volunteer tapped: which of the 3 pictures, and where on it (0 to 1 from the left and from the top). */
export type Tap = { image_index: number; x: number; y: number };

export type Volunteer = { id: string; nickname: string; tutorial_done: boolean };

export type VolunteerDetail = Volunteer & { checks_done: number; gold_answered: number; accuracy: number | null };

/** A circle around a planted mistake. x, y and r are 0 to 1 fractions of the image's width (SPEC section 9). */
export type Circle = { x: number; y: number; r: number };

export type TutorialItem = {
	id: string;
	structure: string;
	structure_label: string;
	plain_explanation: string;
	images: string[];
	truth: Answer;
	explanation: string;
	/** The correct outline on the same 3 slices. */
	correct_images: string[];
	/** Where the planted mistake is, or null for an outline that is right. */
	marker: (Circle & { image_index: number }) | null;
};

/** One check as a volunteer sees it. It never says whether the outline is broken or whether the answer is known. */
export type CheckItem = {
	id: string;
	case_number: number;
	structure: string;
	structure_label: string;
	plain_explanation: string;
	images: string[];
	/** Where to look for this structure, in plain words. */
	where: string;
	/** A correct outline of the same structure on the teaching scan (case 26), so it says nothing about this item. */
	reference_url: string;
};

/** The learning guide: everything comes from the teaching scan, case 26, which is never checked. */
export type Guide = {
	maps: { url: string; legend: { structure: string; label: string; color: string }[] }[];
	structures: {
		structure: string;
		label: string;
		plain_explanation: string;
		where: string;
		looks_like: string;
		image_plain_url: string;
		image_outlined_url: string;
	}[];
	mistakes: {
		variant: "spill" | "fragment" | "missing";
		answer: "too_much" | "too_little";
		structure: string;
		structure_label: string;
		correct_url: string;
		broken_url: string;
		marker: Circle;
		/** Drawn bigger than any real check, so a first-timer can see it; the screen says so. */
		exaggerated?: boolean;
	}[];
};

export type Progress = { done: number };

export type AnswerCounts = { right: number; too_much: number; too_little: number };

export type ReviewItem = {
	id: string;
	case_number: number;
	case_id: string;
	structure: string;
	structure_label: string;
	is_gold: boolean;
	votes: number;
	answers: AnswerCounts;
	concern: number | null;
	flagged: boolean;
	taps: Tap[];
	handed_out_assignment_id: string | null;
	image_urls: string[];
};

export type ReviewCase = {
	case_number: number;
	case_id: string;
	structures: string[];
	concern: number | null;
	flagged: boolean;
	handed_out: boolean;
};

/**
 * How carefully a volunteer's answers were given (flask-server/services/second_look_care.py). An answer looks careful
 * unless it was too fast (under 1.5 s), a quick mouse answer that never touched the pictures, or inside an unlikely run
 * of one answer. `care_share` is the share that look careful; it only flags, the vote weight comes from known answers.
 */
export type CareRecord = {
	checks: number;
	careful: number;
	care_share: number | null;
	too_fast: number;
	unlooked: number;
	in_streaks: number;
	longest_run: { answer: Answer; length: number } | null;
	pointer_checks: number;
	on_pictures_share: number | null;
	median_travel_px: number | null;
	median_pauses: number | null;
};

export type ReviewVolunteer = {
	id: string;
	nickname: string;
	checks_done: number;
	gold_answered: number;
	accuracy: number | null;
	weight: number;
	care: CareRecord;
};

export type Review = {
	items: ReviewItem[];
	cases: ReviewCase[];
	volunteers: ReviewVolunteer[];
	settings: { threshold: number; min_votes: number };
};

export type PilotReport = {
	items_evaluated: number;
	broken_items: number;
	caught: number;
	missed: number;
	false_flags: number;
	catch_rate: number | null;
	false_flag_rate: number | null;
	median_seconds_per_check: number | null;
	cases_total: number;
	cases_flagged: number;
	expert_open_share: number | null;
	/** The contract does not fix this shape, so the page does not read it. */
	per_volunteer: unknown[];
};

export type Milestone = { checks: number; reached: boolean };

/**
 * A volunteer's hours page (services/second_look_hours.py). Hours follow the amount of careful work: every check that
 * was not rushed (under `fast_seconds`) earns `standard_seconds`, the median time careful volunteers take, so
 * `counted_ms` is `credited_checks` times that. The record is `unlocked` (hours confirmed) once at least `bar.min_gold`
 * hidden test checks are answered with at least `bar.min_share` of them right.
 */
export type HoursRecord = {
	volunteer: { id: string; nickname: string };
	checks_done: number;
	credited_checks: number;
	rushed_checks: number;
	standard_seconds: number;
	fast_seconds: number;
	counted_ms: number;
	/** counted_ms in hours, to 2 decimals. */
	hours: number;
	/** Dates as YYYY-MM-DD, or null before the first check. */
	first_check_on: string | null;
	last_check_on: string | null;
	unlocked: boolean;
	gold_answered: number;
	gold_correct: number;
	gold_share: number | null;
	bar: { min_gold: number; min_share: number; gold_every: number };
	/** The code printed on the record (ABCD-EFGH-JKLM), sent only while the record is unlocked. */
	code: string | null;
	milestones: Milestone[];
	impact: { cases_checked: number; problems_confirmed: number; cases_sent_to_expert: number };
	care: CareRecord;
};

/** What the public verify page shows for a code: the record as it is now, and nothing about the account. */
export type VerifiedRecord = Pick<HoursRecord, "checks_done" | "credited_checks" | "rushed_checks" | "standard_seconds" | "fast_seconds" | "counted_ms" | "hours" | "first_check_on" | "last_check_on" | "unlocked" | "bar"> & {
	nickname: string;
	code: string;
};

/** `pointer` is how the pointer behaved during the check (pointerCare.ts), for the care signals. */
export type VoteBody = { volunteer_id: string; item_id: string; answer: Answer; tap: Tap | null; elapsed_ms: number; pointer?: PointerSummary };

export type HandoffResult = { created: { case_number: number; assignment_id: string }[] };

export type { ApiResult, Person };

const SL = "/second-look";
const id = (value: string) => encodeURIComponent(value);

export const joinAsVolunteer = (nickname: string) =>
	call<{ volunteer: Volunteer }>(`${SL}/volunteers`, { method: "POST", body: JSON.stringify({ nickname }) });

export const fetchVolunteer = (volunteerId: string) => call<{ volunteer: VolunteerDetail }>(`${SL}/volunteers/${id(volunteerId)}`);

export const fetchHours = (volunteerId: string) => call<{ record: HoursRecord }>(`${SL}/volunteers/${id(volunteerId)}/hours`);

/** Public: anyone can check a printed record's code. Spaces are dropped and letters made capital, as the server reads it. */
export const verifyRecord = (code: string) => call<{ record: VerifiedRecord }>(`${SL}/verify/${id(code.toUpperCase().replace(/\s+/g, ""))}`);

export const fetchTutorial = () => call<{ items: TutorialItem[] }>(`${SL}/tutorial`);

export const fetchGuide = () => call<Guide>(`${SL}/guide`);

export const finishTutorial = (volunteerId: string) =>
	call<{ ok: true }>(`${SL}/volunteers/${id(volunteerId)}/tutorial-done`, { method: "POST" });

export const fetchNext = (volunteerId: string) =>
	call<{ item: CheckItem | null; progress: Progress }>(`${SL}/next?volunteer_id=${id(volunteerId)}`);

export const postVote = (vote: VoteBody) =>
	call<{ ok: true; progress: Progress }>(`${SL}/votes`, { method: "POST", body: JSON.stringify(vote) });

export const fetchReview = () => call<Review>(`${SL}/review`);

export const fetchPilotReport = () => call<PilotReport>(`${SL}/pilot-report`);

export const handOff = (assigneeId: string, caseNumbers?: number[]) =>
	call<HandoffResult>(`${SL}/handoff`, {
		method: "POST",
		body: JSON.stringify(caseNumbers ? { assignee_id: assigneeId, case_numbers: caseNumbers } : { assignee_id: assigneeId }),
	});

/** Everyone who can be given cases in the built-in project: the hand-off picker's list. */
export const fetchAssignees = () => fetchPeople();

/** A circle the server sent, or null when its numbers are not usable (nothing is drawn rather than something wrong). */
export const usableCircle = (c: Partial<Circle> | null | undefined): Circle | null =>
	c && [c.x, c.y, c.r].every((v) => typeof v === "number" && Number.isFinite(v)) ? { x: c.x!, y: c.y!, r: Math.max(c.r!, 0.03) } : null;

/** The URL an <img> should load. The server sends a path under /api; a full URL is used as it is. */
export function imageSrc(url: string): string {
	if (/^https?:\/\//i.test(url)) return url;
	return url.startsWith("/") ? `${API_BASE}${url}` : `${API_BASE}/${url}`;
}

/** The scoring contract's rule: any "something is off" answer counts as right when the outline really is broken. */
export const isCorrect = (truth: Answer, answer: Answer) => (truth === "right") === (answer === "right");

export const answerLabel = (answer: Answer) => ANSWERS.find((a) => a.value === answer)?.label ?? answer;
