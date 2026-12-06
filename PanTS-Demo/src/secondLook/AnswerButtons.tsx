import { useEffect, useRef } from "react";
import { IconCircleCheck, IconCircleMinus, IconCirclePlus } from "@tabler/icons-react";
import { ANSWERS, type Answer } from "./api";

// The three answer buttons, with 1, 2 and 3 on the keyboard (what each one means is on the Learn screens). While `disabled`, they stay focusable (aria-disabled)
// so a keyboard user's focus is not thrown back to the top of the page between checks.

const ICONS: Record<Answer, typeof IconCircleCheck> = { right: IconCircleCheck, too_much: IconCirclePlus, too_little: IconCircleMinus };
export default function AnswerButtons({ onAnswer, disabled, chosen = null }: {
	onAnswer: (answer: Answer) => void;
	disabled: boolean;
	/** The answer already given, highlighted (the tutorial shows it next to the feedback). */
	chosen?: Answer | null;
}) {
	return (
		<div className="sl-answers" role="group" aria-label="Your answer">
			{ANSWERS.map(({ value, label, key }) => {
				const Icon = ICONS[value];
				return (
					<button
						key={value}
						type="button"
						className={`sl-answer sl-answer--${value} ${chosen === value ? "sl-answer--chosen" : ""}`}
						aria-disabled={disabled || undefined}
						aria-pressed={chosen ? chosen === value : undefined}
						aria-keyshortcuts={key}
						onClick={() => { if (!disabled) onAnswer(value); }}
					>
						<Icon size={26} stroke={1.8} aria-hidden="true" className="sl-answer-icon" />
						<span className="sl-answer-label">{label}</span>
						<kbd className="sl-kbd" aria-hidden="true">{key}</kbd>
					</button>
				);
			})}
		</div>
	);
}

/** Answer with 1, 2 or 3 anywhere on the page, except while typing in a field or holding a modifier key. */
export function useAnswerKeys(onAnswer: (answer: Answer) => void, enabled: boolean) {
	const latest = useRef(onAnswer);
	useEffect(() => { latest.current = onAnswer; }, [onAnswer]);
	useEffect(() => {
		if (!enabled) return;
		const onKey = (event: KeyboardEvent) => {
			if (event.defaultPrevented || event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
			const target = event.target as HTMLElement | null;
			if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
			const hit = ANSWERS.find((a) => a.key === event.key);
			if (!hit) return;
			event.preventDefault();
			latest.current(hit.value);
		};
		document.addEventListener("keydown", onKey);
		return () => document.removeEventListener("keydown", onKey);
	}, [enabled]);
}
