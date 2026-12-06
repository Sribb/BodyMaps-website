import { vi } from "vitest";
import type { CareRecord, CheckItem, Guide, HoursRecord, PilotReport, Review, TutorialItem, VerifiedRecord } from "../secondLook/api";
import type { Me } from "./assignmentsFakeServer";

/** A care record (services/second_look_care.py): 30 checks, 28 careful; override anything. */
export const careRecord = (over: Partial<CareRecord> = {}): CareRecord => ({
	checks: 30, careful: 28, care_share: 28 / 30, too_fast: 2, unlooked: 0, in_streaks: 0,
	longest_run: { answer: "right", length: 6 }, pointer_checks: 24, on_pictures_share: 0.92, median_travel_px: 640,
	median_pauses: 3, ...over,
});

// A small stand-in for the Second Look API (SPEC.md section 7), behaving like the real one for the paths the screens use.

export type FakeVolunteer = { id: string; nickname: string; tutorial_done: boolean; checks_done: number; gold_answered: number; accuracy: number | null };

const img = (id: string) => [0, 1, 2].map((k) => `/api/second-look/items/${id}/images/${k}.png`);

const correct = (id: string) => [0, 1, 2].map((k) => `/api/second-look/items/${id}/correct/${k}.png`);
const practice = (id: string, structure: string, label: string, truth: TutorialItem["truth"], marker: TutorialItem["marker"], explanation: string): TutorialItem => ({
	id, structure, structure_label: label, plain_explanation: `What the ${label.toLowerCase()} does.`, images: img(id), truth, explanation, correct_images: correct(id), marker,
});

/** Six practice items from the teaching scan: 2 originals, a spill, a fragment and 2 missing pieces. */
export const TUTORIAL: TutorialItem[] = [
	practice("t1", "spleen", "Spleen", "right", null, "The outline hugs the spleen's edge in every picture."),
	practice("t2", "liver", "Liver", "too_much", { image_index: 1, x: 0.3, y: 0.4, r: 0.12 }, "In picture 2 the outline spills into the stomach next door."),
	practice("t3", "kidney_left", "Left kidney", "too_little", { image_index: 2, x: 0.6, y: 0.5, r: 0.1 }, "In picture 3 a bite is missing from the edge of the kidney."),
	practice("t4", "stomach", "Stomach", "too_much", { image_index: 0, x: 0.7, y: 0.2, r: 0.08 }, "A stray piece floats outside the stomach in picture 1."),
	practice("t5", "pancreas", "Pancreas", "right", null, "The outline follows the thin pancreas the whole way."),
	practice("t6", "kidney_right", "Right kidney", "too_little", { image_index: 1, x: 0.4, y: 0.6, r: 0.1 }, "In picture 2 the bottom of the kidney is left out."),
];

const guideImg = (name: string) => `/api/second-look/guide/images/${name}.png`;
const STRUCTURE_TEXT: [string, string, string, string][] = [
	["liver", "Liver", "On the left side of the picture (the person's right), under the ribs. It is the biggest organ you will see.", "A large, smooth, even gray shape that fills much of that side."],
	["spleen", "Spleen", "On the right side of the picture (the person's left), toward the back, tucked against the ribs.", "A smooth gray shape like a curved wedge, about the same gray as the liver."],
	["kidney_left", "Left kidney", "On the right side of the picture (the person's left), toward the back, beside the spine.", "A bean shape. In many scans it looks a little brighter than the liver."],
	["kidney_right", "Right kidney", "On the left side of the picture (the person's right), toward the back, beside the spine, just below the liver.", "A bean shape. In many scans it looks a little brighter than the liver."],
	["stomach", "Stomach", "Near the front, toward the right side of the picture (the person's left).", "A bag that can hold food, fluid or air, so its inside can look gray, darker, or partly black. Follow its wall."],
	["gall_bladder", "Gallbladder", "Tucked under the liver, on the left side of the picture (the person's right).", "A small, pear-shaped sac, darker than the liver because it holds fluid."],
	["pancreas", "Pancreas", "In the middle, behind the stomach and in front of the spine, stretching sideways.", "A long, thin, slightly bumpy gray strip. It is the hardest one to spot, so take your time."],
];

export const GUIDE: Guide = {
	maps: [{
		url: guideImg("map_0"),
		legend: [...STRUCTURE_TEXT.map(([structure, label], i) => ({ structure, label, color: `hsl(${i * 50}, 80%, 55%)` })), { structure: "aorta", label: "Aorta", color: "#e11d48" }],
	}],
	structures: STRUCTURE_TEXT.map(([structure, label, where, looks_like]) => ({
		structure, label, where, looks_like, plain_explanation: `What the ${label.toLowerCase()} does.`,
		image_plain_url: guideImg(`${structure}_plain`), image_outlined_url: guideImg(`${structure}_outlined`),
	})),
	mistakes: [
		{ variant: "spill", answer: "too_much", structure: "liver", structure_label: "Liver", correct_url: guideImg("spill_correct"), broken_url: guideImg("spill_broken"), marker: { x: 0.4, y: 0.5, r: 0.15 }, exaggerated: true },
		{ variant: "fragment", answer: "too_much", structure: "stomach", structure_label: "Stomach", correct_url: guideImg("fragment_correct"), broken_url: guideImg("fragment_broken"), marker: { x: 0.7, y: 0.3, r: 0.1 }, exaggerated: true },
		{ variant: "missing", answer: "too_little", structure: "kidney_left", structure_label: "Left kidney", correct_url: guideImg("missing_correct"), broken_url: guideImg("missing_broken"), marker: { x: 0.5, y: 0.6, r: 0.12 }, exaggerated: true },
	],
};

export const checkItem = (id: string, over: Partial<CheckItem> = {}): CheckItem => ({
	id, case_number: 12, structure: "pancreas", structure_label: "Pancreas", plain_explanation: "The pancreas helps you digest food and controls blood sugar.", images: img(id),
	where: "In the middle, behind the stomach and in front of the spine, stretching sideways.", reference_url: guideImg("pancreas_outlined"), ...over,
});

export const REVIEW: Review = {
	settings: { threshold: 0.34, min_votes: 3 },
	volunteers: [
		{ id: "v1", nickname: "Heron", checks_done: 30, gold_answered: 6, accuracy: 0.875, weight: 1.95, care: careRecord() },
		{ id: "v2", nickname: "Otter", checks_done: 12, gold_answered: 2, accuracy: 0.5, weight: 0,
			care: careRecord({ checks: 12, careful: 5, care_share: 5 / 12, too_fast: 6, unlooked: 2, in_streaks: 4 }) },
	],
	cases: [
		{ case_number: 3, case_id: "PanTS_00000003", structures: ["Liver", "Spleen"], concern: 0.1, flagged: false, handed_out: false },
		{ case_number: 12, case_id: "PanTS_00000012", structures: ["Pancreas", "Stomach"], concern: 0.8, flagged: true, handed_out: false },
		{ case_number: 7, case_id: "PanTS_00000007", structures: ["Left kidney"], concern: 0.5, flagged: true, handed_out: false },
		{ case_number: 9, case_id: "PanTS_00000009", structures: ["Gallbladder"], concern: 0.6, flagged: true, handed_out: true },
		{ case_number: 15, case_id: "PanTS_00000015", structures: ["Right kidney"], concern: null, flagged: false, handed_out: false },
	],
	items: [
		{ id: "i12a", case_number: 12, case_id: "PanTS_00000012", structure: "pancreas", structure_label: "Pancreas", is_gold: false, votes: 4, answers: { right: 1, too_much: 3, too_little: 0 }, concern: 0.8, flagged: true, taps: [{ image_index: 1, x: 0.4, y: 0.6 }, { image_index: 1, x: 0.42, y: 0.58 }, { image_index: 2, x: 0.1, y: 0.2 }], handed_out_assignment_id: null, image_urls: img("i12a") },
		{ id: "i12g", case_number: 12, case_id: "PanTS_00000012", structure: "stomach", structure_label: "Stomach", is_gold: true, votes: 3, answers: { right: 3, too_much: 0, too_little: 0 }, concern: 0, flagged: false, taps: [], handed_out_assignment_id: null, image_urls: img("i12g") },
		{ id: "i7", case_number: 7, case_id: "PanTS_00000007", structure: "kidney_left", structure_label: "Left kidney", is_gold: false, votes: 3, answers: { right: 1, too_much: 0, too_little: 2 }, concern: 0.5, flagged: true, taps: [{ image_index: 0, x: 0.7, y: 0.3 }], handed_out_assignment_id: null, image_urls: img("i7") },
		{ id: "i9", case_number: 9, case_id: "PanTS_00000009", structure: "gall_bladder", structure_label: "Gallbladder", is_gold: false, votes: 3, answers: { right: 1, too_much: 2, too_little: 0 }, concern: 0.6, flagged: true, taps: [], handed_out_assignment_id: "a9", image_urls: img("i9") },
		{ id: "i3", case_number: 3, case_id: "PanTS_00000003", structure: "liver", structure_label: "Liver", is_gold: false, votes: 3, answers: { right: 3, too_much: 0, too_little: 0 }, concern: 0.1, flagged: false, taps: [], handed_out_assignment_id: null, image_urls: img("i3") },
	],
};

export const PILOT: PilotReport = {
	items_evaluated: 20, broken_items: 8, caught: 7, missed: 1, false_flags: 2, catch_rate: 0.875, false_flag_rate: 2 / 12,
	median_seconds_per_check: 4.2, cases_total: 4, cases_flagged: 3, expert_open_share: 0.75, per_volunteer: [],
};

/** An hours record for volunteer `id`, confirmed, 28 credited checks at 5 seconds out of 30; override anything. */
export const hoursRecord = (id = "v9", over: Partial<HoursRecord> = {}): HoursRecord => ({
	volunteer: { id, nickname: "Heron" },
	checks_done: 30, credited_checks: 28, rushed_checks: 2, standard_seconds: 5, fast_seconds: 1.5,
	counted_ms: 28 * 5000, hours: 0.04, first_check_on: "2026-11-28", last_check_on: "2026-11-30",
	unlocked: true, gold_answered: 6, gold_correct: 5, gold_share: 5 / 6,
	bar: { min_gold: 5, min_share: 0.7, gold_every: 5 }, code: "ABCD-EFGH-JKLM",
	milestones: [{ checks: 10, reached: true }, { checks: 50, reached: false }, { checks: 100, reached: false }],
	impact: { cases_checked: 12, problems_confirmed: 3, cases_sent_to_expert: 1 },
	care: careRecord(),
	...over,
});

/** What the public verify page gets for a record. */
export const verifiedRecord = (over: Partial<VerifiedRecord> = {}): VerifiedRecord => ({
	nickname: "Heron", code: "ABCD-EFGH-JKLM", checks_done: 30, credited_checks: 28, rushed_checks: 2,
	standard_seconds: 5, fast_seconds: 1.5, counted_ms: 28 * 5000, hours: 0.04,
	first_check_on: "2026-11-28", last_check_on: "2026-11-30", unlocked: true,
	bar: { min_gold: 5, min_share: 0.7, gold_every: 5 }, ...over,
});

export type SlFake = {
	me: Me;
	volunteers: FakeVolunteer[];
	queue: CheckItem[];
	votes: Record<string, unknown>[];
	review: Review;
	pilot: PilotReport;
	guide: Guide;
	/** Hours records by volunteer id (GET /second-look/volunteers/<id>/hours). */
	hours: Record<string, HoursRecord>;
	/** Public records by code as stored: capitals, no dashes (GET /second-look/verify/<code>). */
	verified: Record<string, VerifiedRecord>;
	calls: { method: string; path: string; body?: Record<string, unknown> }[];
	/** "POST /second-look/votes" and the like: the status (and optional reason code) to answer once; 0 is a network failure. */
	failNext: Record<string, number | { status: number; reason: string }>;
	install: () => void;
};

// A fresh copy on every read, like a real response body: the screens must never share objects with the "server".
const json = (body: unknown, status = 200) => ({
	ok: status < 400, status, json: async () => structuredClone(body), text: async () => "", headers: { get: () => "application/json" },
});

const PEOPLE = [
	{ id: "u1", name: "Rad One", email: "r1@x.org", annotator: true, manager: false },
	{ id: "u2", name: "Rad Two", email: "r2@x.org", annotator: true, manager: false },
	{ id: "u5", name: "Pat Plain", email: "pat@clinic.org", annotator: false, manager: false },
];

export function makeSlFake(me: Partial<Me> = {}): SlFake {
	const fake: SlFake = {
		me: { id: "u1", email: "r1@x.org", name: "Rad One", plan: "free", account_type: null, roles: [], ...me },
		volunteers: [],
		queue: [],
		votes: [],
		review: structuredClone(REVIEW),
		pilot: { ...PILOT },
		guide: structuredClone(GUIDE),
		hours: {},
		verified: {},
		calls: [],
		failNext: {},
		install() {
			let counter = 0;
			global.fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
				const u = String(url);
				const method = init?.method ?? "GET";
				const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined;
				if (u.includes("/api/auth/me")) return json({ user: { ...fake.me } });
				if (!u.includes("/api/second-look") && !u.includes("/api/assignments")) return json({});
				const full = u.slice(u.indexOf("/api") + 4);
				const path = full.split("?")[0];
				fake.calls.push({ method, path: full, body });
				const forced = fake.failNext[`${method} ${path}`];
				if (forced !== undefined) {
					delete fake.failNext[`${method} ${path}`];
					if (forced === 0) throw new TypeError("network down");
					return typeof forced === "number"
						? json({ error: "Server said no." }, forced)
						: json({ error: "Server said no.", reason: forced.reason }, forced.status);
				}
				const refuse = (status: number, reason: string, error: string) => json({ error, reason }, status);
				const manager = fake.me.roles.includes("annotation_manager");
				const hoursOf = /^\/second-look\/volunteers\/([^/]+)\/hours$/.exec(path);
				if (method === "GET" && hoursOf) {
					const rec = fake.hours[decodeURIComponent(hoursOf[1])];
					return rec ? json({ record: rec }) : refuse(404, "no_such_volunteer", "No such volunteer.");
				}
				const code = /^\/second-look\/verify\/([^/]+)$/.exec(path);
				if (method === "GET" && code) {
					const rec = fake.verified[decodeURIComponent(code[1]).toUpperCase().replace(/[\s-]/g, "")];
					return rec ? json({ record: rec }) : refuse(404, "no_such_record", "No record matches this code.");
				}
				const vol = /^\/second-look\/volunteers\/([^/]+)(\/tutorial-done)?$/.exec(path);
				if (method === "POST" && path === "/second-look/volunteers") {
					const nickname = String(body?.nickname ?? "").trim();
					if (!nickname || nickname.length > 40) return json({ error: "Choose a nickname of 1 to 40 characters." }, 400);
					const v: FakeVolunteer = { id: `v${++counter}`, nickname, tutorial_done: false, checks_done: 0, gold_answered: 0, accuracy: null };
					fake.volunteers.push(v);
					return json({ volunteer: { id: v.id, nickname: v.nickname, tutorial_done: v.tutorial_done } }, 201);
				}
				if (vol) {
					const v = fake.volunteers.find((x) => x.id === decodeURIComponent(vol[1]));
					if (!v) return refuse(404, "no_such_volunteer", "No such volunteer.");
					if (vol[2] && method === "POST") { v.tutorial_done = true; return json({ ok: true }); }
					if (method === "GET") return json({ volunteer: { ...v } });
				}
				if (method === "GET" && path === "/second-look/tutorial") return json({ items: TUTORIAL });
				if (method === "GET" && path === "/second-look/guide") return json(fake.guide);
				if (method === "GET" && path === "/second-look/next") {
					const vid = new URL(u, "http://x").searchParams.get("volunteer_id");
					const v = fake.volunteers.find((x) => x.id === vid);
					if (!v) return refuse(404, "no_such_volunteer", "No such volunteer.");
					if (!v.tutorial_done) return refuse(409, "tutorial_needed", "Finish the practice examples first.");
					const answered = new Set(fake.votes.filter((x) => x.volunteer_id === vid).map((x) => x.item_id));
					const item = fake.queue.find((i) => !answered.has(i.id)) ?? null;
					return json({ item, progress: { done: v.checks_done } });
				}
				if (method === "POST" && path === "/second-look/votes") {
					const v = fake.volunteers.find((x) => x.id === body?.volunteer_id);
					if (!v) return refuse(404, "no_such_volunteer", "No such volunteer.");
					if (!v.tutorial_done) return refuse(409, "tutorial_needed", "Finish the practice examples first.");
					if (TUTORIAL.some((t) => t.id === body?.item_id)) return refuse(400, "tutorial_item", "Practice answers are not votes.");
					if (fake.votes.some((x) => x.item_id === body?.item_id && x.volunteer_id === body?.volunteer_id)) return refuse(409, "repeat_vote", "Already answered.");
					fake.votes.push(body!);
					v.checks_done += 1;
					return json({ ok: true, progress: { done: v.checks_done } }, 201);
				}
				if (!manager) return refuse(403, "forbidden", "You don't have access to this.");
				if (method === "GET" && path === "/second-look/review") return json(fake.review);
				if (method === "GET" && path === "/second-look/pilot-report") return json(fake.pilot);
				if (method === "GET" && path === "/assignments/people") return json({ people: PEOPLE });
				if (method === "POST" && path === "/second-look/handoff") {
					const open = fake.review.cases.filter((c) => c.flagged && !c.handed_out);
					const wanted = (body?.case_numbers as number[] | undefined) ?? open.map((c) => c.case_number);
					// Like the server, a case already sent is skipped, so a second click creates nothing.
					const fresh = open.filter((c) => wanted.includes(c.case_number));
					for (const c of fresh) c.handed_out = true;
					return json({ created: fresh.map((c) => ({ case_number: c.case_number, assignment_id: `a-${c.case_number}` })) });
				}
				return json({ error: "unexpected" }, 500);
			}) as unknown as typeof fetch;
		},
	};
	return fake;
}
