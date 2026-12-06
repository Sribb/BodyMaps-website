import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../contexts/authContext";
import { type FakeVolunteer, type SlFake, checkItem, hoursRecord, makeSlFake } from "../test/secondLookFakeServer";
import SecondLookPage from "./SecondLookPage";
import { VOLUNTEER_KEY, clearVolunteerId, readVolunteerId, saveVolunteerId } from "./storage";

let fake: SlFake;

const open = () =>
	render(
		<AuthProvider>
			<MemoryRouter initialEntries={["/second-look"]}>
				<Routes>
					<Route path="/second-look" element={<SecondLookPage />} />
					<Route path="/case/:id" element={<p>viewer</p>} />
					<Route path="/second-look/hours" element={<p>hours page</p>} />
				</Routes>
			</MemoryRouter>
		</AuthProvider>,
	);

const volunteer = (over: Partial<FakeVolunteer> = {}): FakeVolunteer => ({
	id: "v9", nickname: "Heron", tutorial_done: true, checks_done: 5, gold_answered: 1, accuracy: 0.67, ...over,
});

/** A returning volunteer: saved in this browser and known to the server. */
const returning = (over: Partial<FakeVolunteer> = {}) => {
	const v = volunteer(over);
	fake.volunteers.push(v);
	localStorage.setItem(VOLUNTEER_KEY, v.id);
	return v;
};

/** jsdom has no PointerEvent: a mouse event carrying the pointer fields the care tracker reads. */
const pointer = (type: string, target: Element, x: number, y: number, pointerType = "mouse") => {
	const e = new MouseEvent(type, { bubbles: true, clientX: x, clientY: y });
	Object.defineProperty(e, "pointerType", { value: pointerType });
	target.dispatchEvent(e);
};

/** jsdom never loads images, so the test says when the three pictures have arrived. */
const loadPictures = () => screen.getAllByAltText(/picture \d of 3/).forEach((img) => fireEvent.load(img));

const votes = () => fake.votes as { answer: string; tap: unknown; elapsed_ms: number; item_id: string; volunteer_id: string }[];

/** Words that would tell a volunteer whether a check was right. They belong to the practice round only. */
// Case-sensitive on purpose: the check card's own "Check this outline" is fine, the practice caption "This outline" is not.
const FEEDBACK = /That's right|Not quite|Good catch|You got \d|The correct outline|This outline|The mistake is/;

/** Click Next through every Learn screen to the practice. */
async function throughLearn(user: ReturnType<typeof userEvent.setup>) {
	await screen.findByTestId("learn");
	while (!screen.queryByRole("button", { name: "Start the practice" })) await user.click(screen.getByRole("button", { name: /Next/ }));
	await user.click(screen.getByRole("button", { name: "Start the practice" }));
	await screen.findByTestId("tutorial");
}

/** From the first join screen to the nickname field. */
async function toNickname(user: ReturnType<typeof userEvent.setup>) {
	await user.click(await screen.findByRole("button", { name: /Get started/ }));
	return screen.getByLabelText("Choose a nickname");
}

beforeEach(() => {
	localStorage.clear();
	fake = makeSlFake();
	fake.install();
});

describe("joining", () => {
	it("explains why it matters, takes a nickname and keeps the volunteer id in this browser", async () => {
		const user = userEvent.setup();
		open();
		expect(await screen.findByRole("heading", { name: "Why your help matters" })).toBeInTheDocument();
		expect(screen.getByText(/experts are short on time/)).toBeInTheDocument();
		expect(screen.getByText("You never change anything. Experts make every fix.")).toBeInTheDocument();
		expect(screen.queryByLabelText("Choose a nickname")).not.toBeInTheDocument(); // one thing at a time

		const field = await toNickname(user);
		expect(field).toHaveFocus();
		await user.type(field, "  Blue Heron ");
		await user.click(screen.getByRole("button", { name: "Start learning" }));

		expect(await screen.findByTestId("learn")).toBeInTheDocument();
		expect(fake.calls.find((c) => c.method === "POST" && c.path === "/second-look/volunteers")?.body).toEqual({ nickname: "Blue Heron" });
		expect(localStorage.getItem(VOLUNTEER_KEY)).toBe("v1");
	});

	it("asks for a nickname before sending anything", async () => {
		const user = userEvent.setup();
		open();
		await toNickname(user);
		await user.click(screen.getByRole("button", { name: "Start learning" }));
		expect(screen.getByRole("alert")).toHaveTextContent("Type a nickname to start.");
		expect(fake.calls.some((c) => c.path === "/second-look/volunteers")).toBe(false);
	});

	it("lets a returning volunteer carry on checking without joining again", async () => {
		returning();
		fake.queue = [checkItem("c1")];
		open();
		expect(await screen.findByTestId("check")).toBeInTheDocument();
		expect(screen.queryByLabelText("Choose a nickname")).not.toBeInTheDocument();
		expect(screen.getByText("Heron")).toBeInTheDocument();
		expect(screen.getByTestId("check-count")).toHaveTextContent("5 checks done");
	});

	it("sends a returning volunteer who has not finished the practice back to Learn", async () => {
		returning({ tutorial_done: false });
		open();
		expect(await screen.findByTestId("learn")).toBeInTheDocument();
	});

	it("starts fresh when the saved volunteer is no longer known", async () => {
		localStorage.setItem(VOLUNTEER_KEY, "gone");
		open();
		expect(await screen.findByRole("heading", { name: "Why your help matters" })).toBeInTheDocument();
		expect(localStorage.getItem(VOLUNTEER_KEY)).toBeNull();
	});

	it("still works when this browser blocks storage", async () => {
		const user = userEvent.setup();
		for (const name of ["getItem", "setItem", "removeItem"] as const) {
			const original = Storage.prototype[name];
			vi.spyOn(Storage.prototype, name).mockImplementation(function (this: Storage, ...args: [string, string?]) {
				if (args[0] === VOLUNTEER_KEY) throw new DOMException("blocked", "SecurityError");
				return (original as (...a: unknown[]) => unknown).apply(this, args) as never;
			});
		}
		expect(() => localStorage.getItem(VOLUNTEER_KEY)).toThrow();
		expect(readVolunteerId()).toBeNull();
		expect(() => saveVolunteerId("v1")).not.toThrow();
		expect(() => clearVolunteerId()).not.toThrow();
		open();
		await user.type(await toNickname(user), "Otter");
		await user.click(screen.getByRole("button", { name: "Start learning" }));
		expect(await screen.findByTestId("learn")).toBeInTheDocument();
	});
});

describe("the practice round", () => {
	it("says after each of the 6 answers whether it was right, with the explanation, then starts the checks", async () => {
		const user = userEvent.setup();
		returning({ tutorial_done: false });
		fake.queue = [checkItem("c1")];
		open();
		await throughLearn(user);
		expect(screen.getByText("Practice, example 1 of 6")).toBeInTheDocument();

		// 1: truth "right", answered "Looks right".
		await user.click(screen.getByRole("button", { name: /Looks right/ }));
		let feedback = screen.getByTestId("tutorial-feedback");
		expect(feedback).toHaveTextContent("That's right.");
		expect(feedback).toHaveTextContent("The outline hugs the spleen's edge in every picture.");
		expect(screen.getByRole("button", { name: "Next example" })).toHaveFocus();
		await user.click(screen.getByRole("button", { name: "Next example" }));

		// 2: truth "too_much", answered with key 1 ("Looks right").
		expect(screen.getByText("Practice, example 2 of 6")).toBeInTheDocument();
		await user.keyboard("1");
		feedback = screen.getByTestId("tutorial-feedback");
		expect(feedback).toHaveTextContent("Not quite.");
		expect(feedback).toHaveTextContent("This outline covers too much.");
		expect(feedback).toHaveTextContent("In picture 2 the outline spills into the stomach next door.");
		await user.keyboard("{Enter}");

		// 3: truth "too_little", answered "Covers too much": something is off, so it counts.
		await user.click(screen.getByRole("button", { name: /Covers too much/ }));
		expect(screen.getByTestId("tutorial-feedback")).toHaveTextContent("Good catch.");
		expect(screen.getByTestId("tutorial-feedback")).toHaveTextContent("misses part of the organ");
		await user.click(screen.getByRole("button", { name: "Next example" }));

		// 4: truth "too_much", key 2. 5: truth "right", key 3. 6: truth "too_little", key 3.
		await user.keyboard("2");
		expect(screen.getByTestId("tutorial-feedback")).toHaveTextContent("That's right.");
		await user.keyboard("{Enter}");
		await user.keyboard("3");
		expect(screen.getByTestId("tutorial-feedback")).toHaveTextContent("Not quite.You said \"Misses part\". This outline is actually fine.");
		await user.keyboard("{Enter}");
		await user.keyboard("3");
		feedback = screen.getByTestId("tutorial-feedback");
		expect(feedback).toHaveTextContent("That's right.");
		expect(feedback).toHaveTextContent("You got 4 of 6 right.");

		await user.click(screen.getByRole("button", { name: "Start checking" }));
		expect(await screen.findByTestId("check")).toBeInTheDocument();
		expect(fake.calls.some((c) => c.method === "POST" && c.path === "/second-look/volunteers/v9/tutorial-done")).toBe(true);
		expect(fake.votes).toHaveLength(0); // practice answers are never sent as votes
	});
});

describe("the checks", () => {
	it("sends the answer, the tapped spot and the time from the pictures loading, then shows the next check", async () => {
		returning();
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Spleen", plain_explanation: "The spleen filters your blood." })];
		let clock = 1000;
		vi.spyOn(performance, "now").mockImplementation(() => clock);
		open();
		expect(await screen.findByRole("heading", { name: "Pancreas" })).toBeInTheDocument();
		loadPictures();

		const second = screen.getByRole("button", { name: /picture 2 of 3/ });
		const img = within(second).getByRole("img");
		vi.spyOn(img, "getBoundingClientRect").mockReturnValue({ left: 100, top: 50, width: 200, height: 200, right: 300, bottom: 250, x: 100, y: 50, toJSON: () => ({}) });
		fireEvent.click(second, { clientX: 150, clientY: 150, detail: 1 });
		expect(screen.getByText(/You marked a spot on picture 2/)).toBeInTheDocument();

		clock = 3500;
		await userEvent.click(screen.getByRole("button", { name: /Covers too much/ }));
		await waitFor(() => expect(votes()).toHaveLength(1));
		expect(votes()[0]).toMatchObject({ volunteer_id: "v9", item_id: "c1", answer: "too_much", tap: { image_index: 1, x: 0.25, y: 0.5 }, elapsed_ms: 2500 });
		expect(votes()[0]).toHaveProperty("pointer.input", "mouse"); // answered with a click

		expect(await screen.findByRole("heading", { name: "Spleen" })).toBeInTheDocument();
		expect(screen.getByTestId("check-count")).toHaveTextContent("6 checks done");
		expect(screen.queryByText(/You marked a spot/)).not.toBeInTheDocument(); // the mark does not carry over
	});

	it("sends a four-number summary of the pointer with each answer, never its path", async () => {
		returning();
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Spleen" })];
		let clock = 1000;
		vi.spyOn(performance, "now").mockImplementation(() => clock);
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		const picture = screen.getByRole("button", { name: /picture 2 of 3/ });
		const looksRight = screen.getByRole("button", { name: /Looks right/ });
		pointer("pointermove", document.body, 0, 0);
		clock = 1100; pointer("pointermove", picture, 30, 40);      // 50 px, onto the pictures
		clock = 1700; pointer("pointermove", picture, 30, 40);      // after a 600 ms rest, still on them
		clock = 2300; pointer("pointermove", looksRight, 30, 140);  // after another rest, 100 px off them
		clock = 2500; pointer("pointerdown", looksRight, 30, 140);
		fireEvent.click(looksRight);
		await waitFor(() => expect(votes()).toHaveLength(1));
		expect(votes()[0]).toMatchObject({
			item_id: "c1", answer: "right", elapsed_ms: 1500,
			pointer: { on_images_ms: 1200, travel_px: 150, pauses: 2, input: "mouse" },
		});
		expect(Object.keys((votes()[0] as unknown as { pointer: object }).pointer).sort()).toEqual(["input", "on_images_ms", "pauses", "travel_px"]);

		await screen.findByRole("heading", { name: "Spleen" });
		clock = 9000;
		loadPictures();
		clock = 12_000;
		fireEvent.keyDown(document.body, { key: "2" });             // the keyboard: the pointer says nothing here
		await waitFor(() => expect(votes()).toHaveLength(2));
		expect(votes()[1]).toMatchObject({ item_id: "c2", pointer: { on_images_ms: 0, travel_px: 0, pauses: 0, input: "keyboard" } });
	});

	it("answers with 1, 2 and 3 once the pictures have loaded, and never says whether an answer was right", async () => {
		const user = userEvent.setup();
		returning({ checks_done: 0 });
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Liver" }), checkItem("c3", { structure_label: "Stomach" }), checkItem("c4", { structure_label: "Spleen" })];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });

		await user.keyboard("1"); // the pictures are not in yet: nothing is sent
		expect(votes()).toHaveLength(0);

		for (const [key, next] of [["1", "Liver"], ["2", "Stomach"], ["3", "Spleen"]] as const) {
			loadPictures();
			await user.keyboard(key);
			expect(await screen.findByRole("heading", { name: next })).toBeInTheDocument();
			expect(screen.queryByTestId("tutorial-feedback")).not.toBeInTheDocument();
			expect(document.body.textContent).not.toMatch(FEEDBACK);
		}
		expect(votes().map((v) => v.answer)).toEqual(["right", "too_much", "too_little"]);
		expect(votes().map((v) => v.tap)).toEqual([null, null, null]);
		expect(votes().map((v) => v.item_id)).toEqual(["c1", "c2", "c3"]);
		for (const v of votes()) expect(Number.isInteger(v.elapsed_ms) && v.elapsed_ms >= 0).toBe(true);
		expect(screen.getByTestId("check-count")).toHaveTextContent("3 checks done");
	});

	it("marks a spot from the keyboard and moves it with the arrow keys", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		screen.getByRole("button", { name: /picture 3 of 3/ }).focus();
		await user.keyboard("{Enter}{ArrowRight}{ArrowRight}{ArrowUp}");
		await user.keyboard("3");
		await waitFor(() => expect(votes()).toHaveLength(1));
		expect(votes()[0].tap).toEqual({ image_index: 2, x: 0.58, y: 0.46 });
	});

	it("says so when everything has been checked, and thanks the volunteer with their count", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		await user.keyboard("1");
		expect(await screen.findByRole("heading", { name: "You've checked everything for now" })).toBeInTheDocument();
		await user.click(within(screen.getByRole("heading", { name: "You've checked everything for now" }).closest("section")!).getByRole("button", { name: "Finish" }));
		const thanks = screen.getByTestId("thanks");
		expect(thanks).toHaveTextContent("Thank you, Heron");
		expect(thanks).toHaveTextContent("6 checks done, 1 of them just now.");
		await user.click(screen.getByRole("button", { name: "Keep checking" }));
		expect(await screen.findByRole("heading", { name: "You've checked everything for now" })).toBeInTheDocument();
	});

	it("celebrates a milestone reached this session and links to the hours page", async () => {
		const user = userEvent.setup();
		returning({ checks_done: 9 });
		fake.hours.v9 = hoursRecord("v9", { checks_done: 10 });
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		await user.keyboard("1");
		await screen.findByRole("heading", { name: "You've checked everything for now" });
		await user.click(within(screen.getByRole("heading", { name: "You've checked everything for now" }).closest("section")!).getByRole("button", { name: "Finish" }));
		const milestones = await within(screen.getByTestId("thanks")).findByTestId("milestones");
		expect(within(milestones).getAllByRole("listitem").map((li) => li.textContent)).toEqual(
			["10 checksReached just now!", "50 checks40 checks to go", "100 checks90 checks to go"],
		);
		await user.click(screen.getByRole("link", { name: "See my hours" }));
		expect(await screen.findByText("hours page")).toBeInTheDocument();
	});

	it("thanks the volunteer without milestones when the hours cannot be loaded", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		await user.click(screen.getByRole("button", { name: "Finish" }));
		expect(screen.getByTestId("thanks")).toHaveTextContent("5 checks done.");
		await waitFor(() => expect(fake.calls.some((c) => c.path === "/second-look/volunteers/v9/hours")).toBe(true));
		expect(screen.queryByTestId("milestones")).toBeNull();
	});

	it("keeps the check screen to the check: no hours or viewer links, no answer explanations on the buttons", async () => {
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		expect(screen.queryByRole("link")).not.toBeInTheDocument();
		expect(screen.getAllByRole("button", { name: /^(Looks right|Covers too much|Misses part)/ }).map((b) => b.textContent)).toEqual(
			["Looks right1", "Covers too much2", "Misses part3"],
		);
	});

	it("finishes from the top bar at any time", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		await user.click(screen.getByRole("button", { name: "Finish" }));
		expect(screen.getByTestId("thanks")).toHaveTextContent("5 checks done.");
	});

	it("keeps the check on screen and offers to try again when an answer cannot be saved", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Liver" })];
		fake.failNext["POST /second-look/votes"] = 0;
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		await user.keyboard("2");
		expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server. Check your connection and try again.");
		expect(screen.getByRole("heading", { name: "Pancreas" })).toBeInTheDocument();
		expect(votes()).toHaveLength(0);

		await user.click(screen.getByRole("button", { name: "Try again" }));
		expect(await screen.findByRole("heading", { name: "Liver" })).toBeInTheDocument();
		expect(votes().map((v) => v.answer)).toEqual(["too_much"]);
		expect(screen.queryByRole("alert")).not.toBeInTheDocument();
	});

	it("explains politely when the next check cannot load", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		fake.failNext["GET /second-look/next"] = 503;
		open();
		expect(await screen.findByRole("alert")).toHaveTextContent("The next check could not load.");
		await user.click(screen.getByRole("button", { name: "Try again" }));
		expect(await screen.findByRole("heading", { name: "Pancreas" })).toBeInTheDocument();
	});

	it("goes back to Learn and the practice when the server says the practice is needed first", async () => {
		returning();
		fake.queue = [checkItem("c1")];
		fake.failNext["GET /second-look/next"] = { status: 409, reason: "tutorial_needed" };
		open();
		expect(await screen.findByTestId("learn")).toBeInTheDocument();
		expect(screen.queryByRole("alert")).not.toBeInTheDocument();
	});

	it("asks the volunteer to join again when the server no longer knows them", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		fake.failNext["POST /second-look/votes"] = { status: 404, reason: "no_such_volunteer" };
		await user.keyboard("1");
		expect(await screen.findByLabelText("Choose a nickname")).toBeInTheDocument();
		expect(screen.getByText(/We could not find your volunteer record, so please join again/)).toBeInTheDocument();
		expect(localStorage.getItem(VOLUNTEER_KEY)).toBeNull();
	});

	it("moves on quietly when a check was already answered", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1"), checkItem("c2", { structure_label: "Liver" })];
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		fake.votes.push({ volunteer_id: "v9", item_id: "c1", answer: "right", tap: null, elapsed_ms: 1 }); // saved from another tab
		loadPictures();
		await user.keyboard("2");
		expect(await screen.findByRole("heading", { name: "Liver" })).toBeInTheDocument();
		expect(fake.calls.filter((c) => c.path === "/second-look/votes")).toHaveLength(1);
		expect(screen.queryByRole("alert")).not.toBeInTheDocument();
	});

	it("keeps the check and explains when the server turns an answer down", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		fake.failNext["POST /second-look/votes"] = { status: 400, reason: "bad_answer" };
		open();
		await screen.findByRole("heading", { name: "Pancreas" });
		loadPictures();
		await user.keyboard("3");
		expect(await screen.findByRole("alert")).toHaveTextContent("Your answer could not be saved. Server said no.");
		expect(screen.getByRole("heading", { name: "Pancreas" })).toBeInTheDocument();
		await user.keyboard("1"); // a different answer can be given straight away
		await waitFor(() => expect(votes().map((v) => v.answer)).toEqual(["right"]));
	});

	it("lets someone else on the same computer join as a new volunteer", async () => {
		const user = userEvent.setup();
		returning();
		fake.queue = [checkItem("c1")];
		open();
		await screen.findByTestId("check");
		await user.click(screen.getByRole("button", { name: "Not you?" }));
		expect(await toNickname(user)).toBeInTheDocument();
		expect(localStorage.getItem(VOLUNTEER_KEY)).toBeNull();
	});
});
