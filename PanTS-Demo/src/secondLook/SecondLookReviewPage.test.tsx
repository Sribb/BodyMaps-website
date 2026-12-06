import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { AuthProvider } from "../contexts/authContext";
import { type SlFake, makeSlFake } from "../test/secondLookFakeServer";
import SecondLookReviewPage from "./SecondLookReviewPage";

let fake: SlFake;

const open = () =>
	render(
		<AuthProvider>
			<MemoryRouter initialEntries={["/second-look/review"]}>
				<Routes>
					<Route path="/second-look/review" element={<SecondLookReviewPage />} />
					<Route path="/second-look" element={<p>volunteer page</p>} />
					<Route path="/assignments" element={<p>assignments page</p>} />
				</Routes>
			</MemoryRouter>
		</AuthProvider>,
	);

const caseCard = (n: number) => screen.getAllByTestId("review-case").find((el) => within(el).queryByRole("heading", { name: `Case ${n}` }))!;

beforeEach(() => {
	localStorage.clear();
	fake = makeSlFake({ roles: ["annotation_manager"] });
	fake.install();
});

describe("the manager's review page", () => {
	it("leads with how few cases an expert needs to open", async () => {
		open();
		const share = await screen.findByTestId("expert-share");
		expect(share).toHaveTextContent("An expert only needs to open");
		// Case 15 has no check with 3 votes yet, so it is not counted as "looked right".
		expect(share).toHaveTextContent("3 of 4 cases");
		expect(share).toHaveTextContent("The other 1 case looked right to the volunteers. 1 more case is still waiting for votes.");
		const headline = screen.getByTestId("headline");
		expect(headline).toHaveTextContent("42checks collected");
		expect(headline).toHaveTextContent("2volunteers");
	});

	it("ranks cases by concern, with votes, badges, tapped spots and a link to the viewer", async () => {
		open();
		await screen.findByTestId("expert-share");
		const order = screen.getAllByTestId("review-case").map((el) => within(el).getByRole("heading").textContent);
		expect(order).toEqual(["Case 12", "Case 9", "Case 7", "Case 3", "Case 15"]);

		const top = caseCard(12);
		expect(top).toHaveTextContent("Flagged");
		expect(top).toHaveTextContent("Not sent yet");
		expect(top).toHaveTextContent("Pancreas, Stomach");
		expect(within(top).getByRole("link", { name: "Open in viewer" })).toHaveAttribute("href", "/case/12");
		expect(within(top).getByRole("meter", { name: "Concern for case 12" })).toHaveAttribute("aria-valuenow", "80");
		// The known-answer check on this case is left out of the counts and the pictures.
		expect(within(top).getAllByText("3 covers too much").length).toBeGreaterThan(0);
		expect(within(top).getAllByTestId("review-item")).toHaveLength(1);
		expect(within(top).getAllByTestId("tap-dot")).toHaveLength(3);
		expect(within(top).getByAltText("Pancreas, picture 2, 2 tapped spots marked")).toBeInTheDocument();

		expect(caseCard(9)).toHaveTextContent("Sent to an expert");
		expect(caseCard(3)).not.toHaveTextContent("Flagged");
		expect(caseCard(15)).toHaveTextContent("No score yet"); // no weighted vote yet: the server sends null
		expect(caseCard(15)).toHaveTextContent("Waiting for votes"); // too few votes to flag: gray, never red
		expect(caseCard(15).querySelector(".sl-concern-track")).toHaveClass("is-waiting");
		expect(caseCard(3)).not.toHaveTextContent("Waiting for votes");
	});

	it("lists every volunteer with their checks, known-answer checks, accuracy and weight", async () => {
		open();
		await screen.findByTestId("expert-share");
		const rows = screen.getAllByTestId("volunteer-row");
		expect(rows.map((r) => Array.from(r.children).map((c) => c.textContent))).toEqual([
			["Heron", "30", "6", "88%", "1.95", "93%2 too fast"],
			["Otter", "12", "2", "50%", "0.00", "42%6 too fast, 2 never on the pictures, 4 answers in a run"],
		]);
		const care = screen.getAllByTestId("volunteer-care");
		expect(care[0].firstElementChild).not.toHaveClass("sl-care--low");
		expect(care[1].firstElementChild).toHaveClass("sl-care--low"); // under 70% looks careful: marked for a closer look
	});

	it("labels the pilot numbers as graded against the planted answers", async () => {
		open();
		const pilot = await screen.findByTestId("pilot-panel");
		expect(pilot).toHaveTextContent("Evaluation, using the planted answers");
		expect(pilot).toHaveTextContent(/we broke some outlines on purpose/);
		expect(pilot).toHaveTextContent("88%7 of 8 broken outlines");
		expect(pilot).toHaveTextContent("17%2 of 12 good outlines");
		expect(pilot).toHaveTextContent("4.2 s");
		expect(pilot).toHaveTextContent("75%3 of 4 cases");
	});

	it("sends the flagged cases not yet handed out to the chosen person, then links to Assignments", async () => {
		const user = userEvent.setup();
		open();
		await screen.findByTestId("expert-share");
		const send = screen.getByTestId("handoff-send");
		expect(send).toHaveTextContent("Send 2 flagged cases");
		expect(send).toHaveAttribute("aria-disabled", "true");
		await user.click(send);
		expect(fake.calls.some((c) => c.path === "/second-look/handoff")).toBe(false);

		const picker = screen.getByLabelText("Who should review them?");
		// Only people who can be given cases are offered.
		expect(within(picker).queryByRole("option", { name: /Pat Plain/ })).not.toBeInTheDocument();
		await user.selectOptions(picker, "u2");
		expect(send).toHaveTextContent("Send 2 flagged cases to Rad Two");
		await user.click(send);

		await waitFor(() => expect(fake.calls.find((c) => c.path === "/second-look/handoff")).toBeTruthy());
		expect(fake.calls.find((c) => c.path === "/second-look/handoff")?.body).toEqual({ assignee_id: "u2", case_numbers: [12, 7] });
		const done = await screen.findByText(/Sent 2 cases to Rad Two/);
		expect(within(done).getByRole("link", { name: "Open Assignments" })).toHaveAttribute("href", "/assignments");
		// The page reloads, so both cases now read as sent.
		await waitFor(() => expect(caseCard(12)).toHaveTextContent("Sent to an expert"));
		expect(caseCard(7)).toHaveTextContent("Sent to an expert");
	});

	it("says nothing new was sent when someone else already sent those cases", async () => {
		const user = userEvent.setup();
		open();
		await screen.findByTestId("expert-share");
		for (const c of fake.review.cases) if (c.flagged) c.handed_out = true; // another manager got there first
		await user.selectOptions(screen.getByLabelText("Who should review them?"), "u2");
		await user.click(screen.getByTestId("handoff-send"));
		expect(await screen.findByText("Those cases had already been sent to an expert, so nothing new was sent.")).toBeInTheDocument();
		expect(screen.queryByText(/Sent 0 cases/)).not.toBeInTheDocument();
		await waitFor(() => expect(screen.getByTestId("handoff-send")).toHaveTextContent("No flagged cases to send"));
	});

	it("shows the error politely when the hand-off fails", async () => {
		const user = userEvent.setup();
		fake.failNext["POST /second-look/handoff"] = 500;
		open();
		await screen.findByTestId("expert-share");
		await user.selectOptions(screen.getByLabelText("Who should review them?"), "u1");
		await user.click(screen.getByTestId("handoff-send"));
		expect(await within(screen.getByTestId("handoff")).findByRole("alert")).toHaveTextContent("Server said no.");
	});
});

describe("someone who is not a manager", () => {
	it("sees a friendly note and nothing is requested", async () => {
		fake.me.roles = [];
		open();
		const note = await screen.findByTestId("no-access");
		expect(note).toHaveTextContent("This page is for project managers");
		expect(within(note).getByRole("link", { name: "Help check outlines" })).toHaveAttribute("href", "/second-look");
		expect(fake.calls.some((c) => c.path.startsWith("/second-look/"))).toBe(false);
	});

	it("sees the same note when the server refuses, even if the page thought otherwise", async () => {
		fake.failNext["GET /second-look/review"] = 403;
		open();
		expect(await screen.findByTestId("no-access")).toBeInTheDocument();
		expect(screen.queryByTestId("expert-share")).not.toBeInTheDocument();
	});
});
