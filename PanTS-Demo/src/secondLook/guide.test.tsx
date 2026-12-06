import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../contexts/authContext";
import { type SlFake, TUTORIAL, checkItem, makeSlFake } from "../test/secondLookFakeServer";
import SecondLookPage from "./SecondLookPage";
import { VOLUNTEER_KEY } from "./storage";

// The learning guide (SPEC section 9): the Learn screens between joining and the practice, the side-by-side practice
// feedback, and the Guide overlay, reference picture and "where" line during the checks.

let fake: SlFake;
type User = ReturnType<typeof userEvent.setup>;

const open = () =>
	render(
		<AuthProvider>
			<MemoryRouter initialEntries={["/second-look"]}>
				<Routes>
					<Route path="/second-look" element={<SecondLookPage />} />
				</Routes>
			</MemoryRouter>
		</AuthProvider>,
	);

const returning = (tutorialDone: boolean) => {
	fake.volunteers.push({ id: "v9", nickname: "Heron", tutorial_done: tutorialDone, checks_done: 0, gold_answered: 0, accuracy: null });
	localStorage.setItem(VOLUNTEER_KEY, "v9");
};
const loadPictures = () => screen.getAllByAltText(/picture \d of 3, with the computer's outline/).forEach((img) => fireEvent.load(img));
const title = () => screen.getByTestId("learn").querySelector("h2")!;
const next = (user: User) => user.click(screen.getByRole("button", { name: /Next/ }));
const srcOf = (el: HTMLElement) => el.getAttribute("src") ?? "";
const FEEDBACK = /That's right|Not quite|Good catch|You got \d|The correct outline|This outline|The mistake is/;

beforeEach(() => {
	localStorage.clear();
	fake = makeSlFake();
	fake.install();
});

const TITLES = [
	"How to read these pictures", "The cyan line",
	"Liver", "Spleen", "Left kidney", "Right kidney", "Stomach", "Gallbladder", "Pancreas",
	"Looks right", "Covers too much", "Misses part", "Two tips",
];
const goTo = async (user: User, name: string) => {
	while (title().getAttribute("aria-label") !== name) await next(user);
};
const throughLearn = async (user: User) => {
	await screen.findByTestId("learn");
	await goTo(user, "Two tips");
	await user.click(screen.getByRole("button", { name: "Start the practice" }));
	await screen.findByTestId("tutorial");
};

describe("the Learn screens", () => {
	it("shows one idea per screen, in order, with Back, Next and a step count", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await screen.findByTestId("learn");
		expect(screen.queryByRole("button", { name: /Back/ })).not.toBeInTheDocument();
		const seen: string[] = [];
		for (let i = 0; i < TITLES.length; i++) {
			expect(screen.getByText(`${i + 1} of ${TITLES.length}`)).toBeInTheDocument();
			seen.push(title().getAttribute("aria-label")!);
			if (i < TITLES.length - 1) {
				await next(user);
				expect(title()).toHaveFocus();
			}
		}
		expect(seen).toEqual(TITLES);
		expect(screen.queryByRole("button", { name: /Next/ })).not.toBeInTheDocument();
		await user.click(screen.getByRole("button", { name: /Back/ }));
		expect(title()).toHaveAccessibleName("Misses part");
		await next(user);
		await user.click(screen.getByRole("button", { name: "Start the practice" }));
		expect(await screen.findByText("Practice, example 1 of 6")).toBeInTheDocument();
	});

	it("starts with how to read a slice: the colored map, its legend and the three reading rules", async () => {
		returning(false);
		open();
		await screen.findByTestId("learn");
		expect(screen.getByText(/seen from the feet, with the front of the body at the top\./)).toBeInTheDocument();
		expect(screen.getByText("Bright white is bone. Black is air. Dark gray is fat. Organs are smooth, medium gray shapes.")).toBeInTheDocument();
		const map = within(screen.getByTestId("guide-map"));
		expect(map.getByRole("img")).toHaveAttribute("alt", expect.stringContaining("Liver, Spleen, Left kidney"));
		expect(map.getAllByRole("listitem").map((li) => li.textContent)).toContain("Aorta");
		expect(screen.queryByTestId("organ-card")).not.toBeInTheDocument();
	});

	it("jumps between Reading, Organs and Answers with the tabs", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await screen.findByTestId("learn");
		expect(screen.getByRole("button", { name: "Reading" })).toHaveAttribute("aria-current", "step");
		await user.click(screen.getByRole("button", { name: "Answers" }));
		expect(title()).toHaveAccessibleName("Looks right");
		expect(screen.getByRole("button", { name: "Answers" })).toHaveAttribute("aria-current", "step");
		await user.click(screen.getByRole("button", { name: "Organs" }));
		expect(title()).toHaveAccessibleName("Liver");
	});

	it("gives each organ its own screen with the plain and outlined pictures, where to look and what it looks like", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await screen.findByTestId("learn");
		await goTo(user, "Liver");
		const liver = within(screen.getByTestId("organ-card"));
		expect(screen.getAllByTestId("organ-card")).toHaveLength(1);
		expect(liver.getByText("The organ")).toBeInTheDocument();
		expect(liver.getByText("Its correct outline")).toBeInTheDocument();
		expect(srcOf(liver.getByAltText("The liver on a scan slice, with no outline drawn"))).toMatch(/liver_plain\.png$/);
		expect(srcOf(liver.getByAltText("The same slice with the liver's correct outline drawn in cyan"))).toMatch(/liver_outlined\.png$/);
		expect(liver.getByText("On the left side of the picture (the person's right), under the ribs. It is the biggest organ you will see.")).toBeInTheDocument();
		expect(liver.getByText("A large, smooth, even gray shape that fills much of that side.")).toBeInTheDocument();
		await goTo(user, "Pancreas");
		expect(screen.getByText("A long, thin, slightly bumpy gray strip. It is the hardest one to spot, so take your time.")).toBeInTheDocument();
	});

	it("gives each answer its own screen, with each mistake next to the correct outline and the spot circled, then two tips", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await screen.findByTestId("learn");
		await goTo(user, "Looks right");
		expect(screen.getByText(/The line hugs the organ's edge all the way around\. Small wobbles are fine\./)).toBeInTheDocument();
		expect(screen.queryByTestId("mistake-example")).not.toBeInTheDocument();

		await next(user);
		expect(screen.getByText(/The line spills past the edge, or an extra piece floats outside the organ\./)).toBeInTheDocument();
		const example = within(screen.getByTestId("mistake-example")); // one at a time
		expect(example.getByText("Correct")).toBeInTheDocument();
		expect(example.getByText("Mistake")).toBeInTheDocument();
		expect(example.getByText("Liver: the line spills over the edge.")).toBeInTheDocument();
		const spill = screen.getByTestId("mistake-example").querySelector("[data-testid='mistake-circle'] circle")!;
		expect([spill.getAttribute("cx"), spill.getAttribute("cy"), spill.getAttribute("r")]).toEqual(["0.4", "0.5", "0.15"]);
		await user.click(example.getByRole("button", { name: "Example 2" }));
		expect(example.getByText("Stomach: an extra piece of outline floats outside.")).toBeInTheDocument();
		expect(screen.getByTestId("mistake-example").querySelectorAll("[data-testid='mistake-circle']")).toHaveLength(1);

		await next(user);
		expect(screen.getByText(/Part of the organ is outside the line\./)).toBeInTheDocument();
		expect(screen.getAllByTestId("mistake-example")).toHaveLength(1);
		expect(screen.queryByRole("button", { name: "Example 2" })).not.toBeInTheDocument();

		await next(user);
		expect(screen.getByText("Check all three pictures. A mistake can be on any one.")).toBeInTheDocument();
		expect(screen.getByText("Not sure? Pick the best fit. Several people check every outline.")).toBeInTheDocument();
	});

	it("says the teaching mistakes are drawn extra big, once, on the first screen that shows one", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await screen.findByTestId("learn");
		await goTo(user, "Covers too much");
		expect(screen.getByTestId("exaggerated-note")).toHaveTextContent(
			"These mistakes are drawn extra big. Real ones are smaller, so look closely at all three pictures.",
		);
		await next(user);
		expect(screen.queryByTestId("exaggerated-note")).not.toBeInTheDocument();
	});

	it("leaves out the extra-big note when the examples are realistic size", async () => {
		const user = userEvent.setup();
		fake.guide.mistakes = fake.guide.mistakes.map((m) => ({ ...m, exaggerated: false }));
		returning(false);
		open();
		await screen.findByTestId("learn");
		await goTo(user, "Covers too much");
		expect(screen.queryByTestId("exaggerated-note")).not.toBeInTheDocument();
	});

	it("lets the volunteer go on to the practice if the guide cannot load", async () => {
		const user = userEvent.setup();
		returning(false);
		fake.failNext["GET /second-look/guide"] = 500;
		open();
		expect(await screen.findByRole("alert")).toHaveTextContent("The guide could not load.");
		await user.click(screen.getByRole("button", { name: "go straight to the practice" }));
		expect(await screen.findByTestId("tutorial")).toBeInTheDocument();
	});
});

describe("the practice feedback", () => {
	it("shows this outline next to the correct outline, with the planted mistake circled", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await throughLearn(user);

		// 1: an outline that is right. Both sides match and nothing is circled.
		await user.click(screen.getByRole("button", { name: /Looks right/ }));
		expect(screen.queryByRole("button", { name: /Looks right/ })).not.toBeInTheDocument(); // the feedback takes the question's place
		let compare = within(screen.getByTestId("practice-compare"));
		expect(compare.getByText("This outline matches the correct one.")).toBeInTheDocument();
		expect(srcOf(compare.getByAltText("This outline of the spleen, picture 2 of 3"))).toBe(`http://localhost${TUTORIAL[0].images[1]}`);
		expect(srcOf(compare.getByAltText("The correct outline of the spleen, picture 2 of 3"))).toBe(`http://localhost${TUTORIAL[0].correct_images[1]}`);
		expect(compare.queryByTestId("mistake-circle")).not.toBeInTheDocument();
		await user.click(screen.getByRole("button", { name: "Next example" }));

		// 2: a spill on picture 2. It opens there, circled, with the correct picture beside it.
		await user.keyboard("2");
		compare = within(screen.getByTestId("practice-compare"));
		expect(compare.getByText("The mistake is on picture 2, circled in orange.")).toBeInTheDocument();
		expect(compare.getByText("This outline")).toBeInTheDocument();
		expect(compare.getByText("The correct outline")).toBeInTheDocument();
		expect(compare.getByRole("button", { name: /Picture 2/ })).toHaveAttribute("aria-pressed", "true");
		const circled = compare.getByAltText("This outline of the liver, picture 2 of 3, with the mistake circled in orange");
		expect(circled.closest("figure")!.querySelector("[data-testid='mistake-circle'] circle")).toHaveAttribute("r", "0.12");
		expect(srcOf(compare.getByAltText("The correct outline of the liver, picture 2 of 3"))).toBe(`http://localhost${TUTORIAL[1].correct_images[1]}`);
		expect(screen.getByTestId("tutorial-feedback")).toHaveTextContent("In picture 2 the outline spills into the stomach next door.");

		// The other pictures are one press away, without the circle.
		await user.click(compare.getByRole("button", { name: /Picture 1/ }));
		expect(compare.queryByTestId("mistake-circle")).not.toBeInTheDocument();
		expect(srcOf(compare.getByAltText("The correct outline of the liver, picture 1 of 3"))).toBe(`http://localhost${TUTORIAL[1].correct_images[0]}`);
	});
});

describe("the Guide during the practice", () => {
	it("opens the Learn screens over a practice example, ignores answer keys while open, and goes back to the same example", async () => {
		const user = userEvent.setup();
		returning(false);
		open();
		await throughLearn(user);
		expect(screen.getByText("Practice, example 1 of 6")).toBeInTheDocument();

		const guideButton = within(screen.getByTestId("tutorial")).getByRole("button", { name: "Guide" });
		await user.click(guideButton);
		const dialog = within(await screen.findByRole("dialog", { name: "Guide" }));
		expect(await dialog.findByRole("heading", { name: "Spleen" })).toBeInTheDocument(); // the organ in this example
		await user.keyboard("1");
		expect(screen.queryByTestId("tutorial-feedback")).not.toBeInTheDocument();

		await user.keyboard("{Escape}");
		expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
		expect(guideButton).toHaveFocus();
		expect(screen.getByText("Practice, example 1 of 6")).toBeInTheDocument();
		await user.keyboard("1");
		expect(await screen.findByTestId("tutorial-feedback")).toBeInTheDocument();
	});
});

describe("the checks", () => {
	it("shows where to look and a small correct outline from the teaching scan, and reveals nothing about the answer", async () => {
		returning(true);
		fake.queue = [checkItem("c1")];
		open();
		const card = within(await screen.findByTestId("check"));
		expect(card.getByTestId("check-where")).toHaveTextContent("In the middle, behind the stomach and in front of the spine, stretching sideways.");
		const reference = within(card.getByTestId("check-reference"));
		expect(reference.getByText("A correct pancreas")).toBeInTheDocument();
		const img = reference.getByRole("img");
		expect(img).toHaveAttribute("alt", "For comparison, a correct outline of the pancreas on a different scan");
		expect(srcOf(img)).toMatch(/\/api\/second-look\/guide\/images\/pancreas_outlined\.png$/);
		expect(checkItem("c1").images.some((u) => srcOf(img).endsWith(u))).toBe(false);
		loadPictures();
		expect(card.queryByTestId("mistake-circle")).not.toBeInTheDocument();
		expect(card.queryByTestId("practice-compare")).not.toBeInTheDocument();
		expect(screen.getByTestId("check").textContent).not.toMatch(FEEDBACK);
	});

	it("opens the Guide over the check, ignores answer keys while open, closes on Escape and keeps the tapped spot", async () => {
		const user = userEvent.setup();
		returning(true);
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Liver" })];
		open();
		await screen.findByTestId("check");
		loadPictures();
		await user.click(screen.getByRole("button", { name: /picture 2 of 3/ }));
		expect(screen.getByText(/You marked a spot on picture 2/)).toBeInTheDocument();

		const guideButton = screen.getByRole("button", { name: "Guide" });
		await user.click(guideButton);
		const dialog = await screen.findByRole("dialog", { name: "Guide" });
		expect(dialog).toHaveAttribute("aria-modal", "true");
		expect(within(dialog).getByRole("button", { name: "Close the guide" })).toHaveFocus();
		expect(await within(dialog).findByRole("heading", { name: "Pancreas" })).toBeInTheDocument(); // opens on the organ being checked

		await user.keyboard("1");
		expect(fake.votes).toHaveLength(0);
		for (let i = 0; i < 8; i++) await user.tab();
		expect(dialog).toContainElement(document.activeElement as HTMLElement);

		await user.keyboard("{Escape}");
		expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
		expect(guideButton).toHaveFocus();
		expect(screen.getByText(/You marked a spot on picture 2/)).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: "Pancreas" })).toBeInTheDocument();

		await user.keyboard("2");
		await waitFor(() => expect(fake.votes).toHaveLength(1));
		expect((fake.votes[0] as { tap: { image_index: number } }).tap.image_index).toBe(1);
	});

	it("reopens where it was left during the same check, and on the new organ for the next check", async () => {
		const user = userEvent.setup();
		returning(true);
		fake.queue = [checkItem("c1"), checkItem("c2", { structure: "liver", structure_label: "Liver" })];
		open();
		await screen.findByTestId("check");
		await user.click(screen.getByRole("button", { name: "Guide" }));
		const dialog = within(await screen.findByRole("dialog"));
		await dialog.findByRole("heading", { name: "Pancreas" });
		await user.click(dialog.getByRole("button", { name: /Next/ }));
		await user.click(dialog.getByRole("button", { name: "Close the guide" }));
		expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

		await user.click(screen.getByRole("button", { name: "Guide" }));
		const again = within(await screen.findByRole("dialog"));
		expect(again.getByRole("heading", { name: "Looks right" })).toBeInTheDocument();
		await user.click(again.getByRole("button", { name: "Answers" }));
		await user.click(again.getByRole("button", { name: /Next/ }));
		await user.click(again.getByRole("button", { name: /Next/ }));
		await user.click(again.getByRole("button", { name: /Next/ }));
		await user.click(again.getByRole("button", { name: "Back to the check" }));
		expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
		expect(fake.calls.filter((c) => c.path === "/second-look/guide")).toHaveLength(1); // fetched once

		loadPictures();
		await user.keyboard("1");
		await screen.findByRole("heading", { name: "Liver" });
		await user.click(screen.getByRole("button", { name: "Guide" }));
		expect(await within(await screen.findByRole("dialog")).findByRole("heading", { name: "Liver" })).toBeInTheDocument();
	});

	it("leaves the time spent in the Guide out of the answer time", async () => {
		const user = userEvent.setup();
		let clock = 1000;
		vi.spyOn(performance, "now").mockImplementation(() => clock);
		returning(true);
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByTestId("check");
		loadPictures(); // the clock starts at 1000
		clock = 2000;
		await user.click(screen.getByRole("button", { name: "Guide" }));
		await screen.findByRole("dialog");
		clock = 9000;
		await user.keyboard("{Escape}");
		clock = 9500;
		await user.keyboard("3");
		await waitFor(() => expect(fake.votes).toHaveLength(1));
		expect((fake.votes[0] as { elapsed_ms: number }).elapsed_ms).toBe(1500); // 1000 before the Guide, 500 after
	});
});
