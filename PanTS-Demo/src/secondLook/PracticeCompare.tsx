import { useState } from "react";
import type { TutorialItem } from "./api";
import CircledImage from "./guide/CircledImage";

// After a practice answer: the outline the volunteer just judged next to the correct one, on the same slice, with a
// planted mistake circled. It opens on the slice with the mistake (the middle one when the outline is right), and the
// other two slices are one press away.

export default function PracticeCompare({ item }: { item: TutorialItem }) {
	const count = item.images.length;
	const markedAt = item.marker && Number.isInteger(item.marker.image_index) && item.marker.image_index >= 0 && item.marker.image_index < count
		? item.marker.image_index
		: null;
	const [k, setK] = useState(markedAt ?? Math.min(1, Math.max(0, count - 1)));
	const correct = Array.isArray(item.correct_images) && item.correct_images.length === count ? item.correct_images : null;
	const label = item.structure_label.toLowerCase();
	const circled = k === markedAt;
	if (count === 0) return null;

	return (
		<div className="sl-compare" data-testid="practice-compare">
			<div className="sl-compare-head">
				<p className="sl-compare-note">
					{markedAt !== null ? `The mistake is on picture ${markedAt + 1}, circled in orange.` : "This outline matches the correct one."}
				</p>
				{count > 1 && (
					<div className="sl-compare-picks" role="group" aria-label="Picture to compare">
						{item.images.map((_, i) => (
							<button key={i} type="button" className={`sl-pick ${i === k ? "sl-pick--on" : ""}`} aria-pressed={i === k} onClick={() => setK(i)}>
								Picture {i + 1}{i === markedAt ? <span className="sl-pick-dot" aria-label=", has the mistake" /> : null}
							</button>
						))}
					</div>
				)}
			</div>
			<div className="sl-pair">
				<CircledImage
					key={`this-${k}`}
					src={item.images[k]}
					caption="This outline"
					circle={circled ? item.marker : null}
					lazy={false}
					alt={`This outline of the ${label}, picture ${k + 1} of ${count}${circled ? ", with the mistake circled in orange" : ""}`}
				/>
				{correct && (
					<CircledImage
						key={`correct-${k}`}
						src={correct[k]}
						caption="The correct outline"
						lazy={false}
						alt={`The correct outline of the ${label}, picture ${k + 1} of ${count}`}
					/>
				)}
			</div>
		</div>
	);
}
