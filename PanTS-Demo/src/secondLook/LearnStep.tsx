import { useState } from "react";
import LearnScreens from "./guide/LearnScreens";
import { useGuide } from "./guide/useGuide";

// Step 2 of the flow: three short screens on reading a scan, the seven organs and the three answers, before any
// practice. A returning volunteer who has finished the practice skips this; the Guide button in the checks reopens it.

export default function LearnStep({ onDone }: { onDone: () => void }) {
	const { guide, error, retry } = useGuide(true);
	const [screen, setScreen] = useState(0);

	if (error) {
		return (
			<p className="sl-banner sl-banner--error" role="alert">
				The guide could not load. {error} <button type="button" className="sl-link-btn" onClick={retry}>Try again</button>{" "}
				or <button type="button" className="sl-link-btn" onClick={onDone}>go straight to the practice</button>.
			</p>
		);
	}
	if (!guide) return <p className="sl-page-note" role="status">Getting the guide ready…</p>;
	return (
		<section className="sl-card sl-learn-card" aria-label="Learn">
			<LearnScreens guide={guide} screen={screen} onScreen={setScreen} finishLabel="Start the practice" onFinish={onDone} />
		</section>
	);
}
