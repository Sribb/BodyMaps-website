import { type ReactNode, useState } from "react";
import { IconCircleCheck, IconCircleMinus, IconCirclePlus } from "@tabler/icons-react";
import { type Answer, type Guide, imageSrc } from "../api";
import CircledImage from "./CircledImage";

// The Learn screens, one idea each (2026-12-05: "one thing at once"): how to read a picture, what the cyan line is, one
// screen per organ, one per answer, then the two tips. The sentences are SPEC section 9's, split up; every picture comes
// from the teaching scan (case 26), which is never checked.

export type Section = "read" | "organs" | "answers";

export type LearnScreen = {
	key: string;
	section: Section;
	title: ReactNode;
	/** The title as plain text, for the heading's accessible name. */
	label: string;
	body: ReactNode;
	/** For organ screens: which structure, so the Guide can open on the organ being checked. */
	structure?: string;
};

export const SECTIONS: { key: Section; label: string }[] = [
	{ key: "read", label: "Reading" },
	{ key: "organs", label: "Organs" },
	{ key: "answers", label: "Answers" },
];

const lower = (label: string) => label.toLowerCase();

const ANSWER_TEXT: { value: Answer; label: string; text: string; Icon: typeof IconCircleCheck }[] = [
	{ value: "right", label: "Looks right", Icon: IconCircleCheck, text: "The line hugs the organ's edge all the way around. Small wobbles are fine." },
	{ value: "too_much", label: "Covers too much", Icon: IconCirclePlus, text: "The line spills past the edge, or an extra piece floats outside the organ." },
	{ value: "too_little", label: "Misses part", Icon: IconCircleMinus, text: "Part of the organ is outside the line." },
];

const VARIANT_TEXT: Record<Guide["mistakes"][number]["variant"], string> = {
	spill: "the line spills over the edge",
	fragment: "an extra piece of outline floats outside",
	missing: "part of the organ is outside the line",
};

/** Every Learn screen for this guide, in order. */
export function buildScreens(guide: Guide): LearnScreen[] {
	const screens: LearnScreen[] = [];
	const map = guide.maps[0];
	screens.push({
		key: "read-slice",
		section: "read",
		title: "How to read these pictures",
		label: "How to read these pictures",
		body: (
			<div className="sl-learn-body">
				{map && (
					<figure className="sl-map" data-testid="guide-map">
						<img
							src={imageSrc(map.url)}
							alt={`A slice through the belly, seen from the feet, with each organ tinted its own color and labeled: ${map.legend.map((l) => l.label).join(", ")}.`}
						/>
						<ul className="sl-legend" aria-label="Colors on this map">
							{map.legend.map((l) => (
								<li key={l.structure}><span className="sl-swatch" style={{ background: l.color }} aria-hidden="true" />{l.label}</li>
							))}
						</ul>
					</figure>
				)}
				<ul className="sl-learn-points">
					<li>Each picture is one thin slice through the belly, seen from the feet, with the front of the body at the top.</li>
					<li>So the person's right side is on your left. That's why the liver is on the left.</li>
					<li>Bright white is bone. Black is air. Dark gray is fat. Organs are smooth, medium gray shapes.</li>
				</ul>
			</div>
		),
	});

	const example = guide.structures[0];
	screens.push({
		key: "read-line",
		section: "read",
		title: "The cyan line",
		label: "The cyan line",
		body: (
			<div className="sl-learn-body">
				<p className="sl-learn-lead">The cyan line is the computer's outline. Does it follow the organ's edge? That is the only question you answer.</p>
				{example && (
					<div className="sl-single">
						<CircledImage src={example.image_outlined_url} caption={`An outline of the ${lower(example.label)} that follows its edge`} alt={`The ${lower(example.label)} with its correct outline drawn in cyan`} />
					</div>
				)}
			</div>
		),
	});

	guide.structures.forEach((s) => {
		screens.push({
			key: `organ-${s.structure}`,
			section: "organs",
			structure: s.structure,
			title: s.label,
			label: s.label,
			body: (
				<div className="sl-learn-body" data-testid="organ-card">
					<p className="sl-learn-lead">{s.plain_explanation}</p>
					<div className="sl-pair">
						<CircledImage src={s.image_plain_url} caption="The organ" alt={`The ${lower(s.label)} on a scan slice, with no outline drawn`} />
						<CircledImage src={s.image_outlined_url} caption="Its correct outline" alt={`The same slice with the ${lower(s.label)}'s correct outline drawn in cyan`} />
					</div>
					<dl className="sl-organ-facts">
						<div><dt>Where to look</dt><dd>{s.where}</dd></div>
						<div><dt>What it looks like</dt><dd>{s.looks_like}</dd></div>
					</dl>
				</div>
			),
		});
	});

	const exaggerated = guide.mistakes.some((m) => m.exaggerated);
	let notedScale = false;
	ANSWER_TEXT.forEach(({ value, label, text, Icon }, i) => {
		const examples = guide.mistakes.filter((m) => m.answer === value);
		const showNote = exaggerated && examples.length > 0 && !notedScale;
		if (showNote) notedScale = true;
		screens.push({
			key: `answer-${value}`,
			section: "answers",
			title: <><Icon size={28} stroke={1.8} aria-hidden="true" className={`sl-answer-icon sl-answer-icon--${value}`} />{label}</>,
			label,
			body: (
				<div className="sl-learn-body" data-testid="answer-screen">
					<p className="sl-learn-lead"><span className="sl-kbd" aria-hidden="true">{i + 1}</span> {text}</p>
					{showNote && (
						<p className="sl-scale-note" data-testid="exaggerated-note">
							These mistakes are drawn extra big. Real ones are smaller, so look closely at all three pictures.
						</p>
					)}
					{value === "right" && example && (
						<div className="sl-single">
							<CircledImage src={example.image_outlined_url} caption="Looks right" alt={`The ${lower(example.label)} with an outline that follows its edge`} />
						</div>
					)}
					{examples.length > 0 && <Examples examples={examples} />}
				</div>
			),
		});
	});

	screens.push({
		key: "tips",
		section: "answers",
		title: "Two tips",
		label: "Two tips",
		body: (
			<div className="sl-learn-body">
				<ol className="sl-tip-list">
					<li>Check all three pictures. A mistake can be on any one.</li>
					<li>Not sure? Pick the best fit. Several people check every outline.</li>
				</ol>
			</div>
		),
	});
	return screens;
}

/** A screen's mistake examples, one at a time, with a switch when there is more than one. */
function Examples({ examples }: { examples: Guide["mistakes"] }) {
	const [k, setK] = useState(0);
	const m = examples[Math.min(k, examples.length - 1)];
	return (
		<div className="sl-example" data-testid="mistake-example">
			<div className="sl-compare-head">
				<p className="sl-example-title">{m.structure_label}: {VARIANT_TEXT[m.variant] ?? "a mistake"}.</p>
				{examples.length > 1 && (
					<div className="sl-compare-picks" role="group" aria-label="Example to show">
						{examples.map((x, i) => (
							<button key={`${x.variant}-${x.structure}`} type="button" className={`sl-pick ${i === k ? "sl-pick--on" : ""}`} aria-pressed={i === k} onClick={() => setK(i)}>
								Example {i + 1}
							</button>
						))}
					</div>
				)}
			</div>
			<div className="sl-pair">
				<CircledImage key={`c-${k}`} src={m.correct_url} caption="Correct" alt={`The ${lower(m.structure_label)} with its correct outline`} />
				<CircledImage key={`b-${k}`} src={m.broken_url} caption="Mistake" circle={m.marker} alt={`The same slice where ${VARIANT_TEXT[m.variant] ?? "the outline is wrong"}, with the spot circled in orange`} />
			</div>
		</div>
	);
}

/** The screen for a structure, or the first screen when it has none (so the Guide opens somewhere useful). */
export function screenFor(screens: LearnScreen[], structure: string | undefined): number {
	const at = structure ? screens.findIndex((s) => s.structure === structure) : -1;
	return at < 0 ? 0 : at;
}
