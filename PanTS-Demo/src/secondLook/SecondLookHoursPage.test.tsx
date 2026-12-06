import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../contexts/authContext";
import { type SlFake, hoursRecord, makeSlFake } from "../test/secondLookFakeServer";
import SecondLookHoursPage from "./SecondLookHoursPage";
import { VOLUNTEER_KEY, readVolunteerId } from "./storage";
import { dateRange, decimalHours, duration } from "./format";

let fake: SlFake;

const open = () =>
	render(
		<AuthProvider>
			<MemoryRouter initialEntries={["/second-look/hours"]}>
				<Routes>
					<Route path="/second-look/hours" element={<SecondLookHoursPage />} />
					<Route path="/second-look" element={<p>checks page</p>} />
				</Routes>
			</MemoryRouter>
		</AuthProvider>,
	);

beforeEach(() => {
	localStorage.clear();
	fake = makeSlFake();
	fake.install();
});

describe("formatting time", () => {
	it("reads like a person would write it", () => {
		expect(duration(0)).toBe("0 min");
		expect(duration(20_000)).toBe("under a minute");
		expect(duration(12 * 60_000 + 59_000)).toBe("12 min");
		expect(duration(65 * 60_000)).toBe("1 h 05 min");
		expect(decimalHours(1.08)).toBe("1.08 hours");
		expect(decimalHours(1)).toBe("1 hour");
		expect(dateRange("2026-11-28", "2026-11-30")).toBe("November 28, 2026 to November 30, 2026");
		expect(dateRange("2026-11-30", "2026-11-30")).toBe("November 30, 2026");
		expect(dateRange(null, null)).toBeNull();
	});
});

describe("the hours page", () => {
	it("asks someone who has not joined on this browser to join first", async () => {
		open();
		expect(await screen.findByTestId("hours-join")).toHaveTextContent("Join Second Look on this browser first");
		expect(fake.calls).toEqual([]);
	});

	it("starts over when the saved volunteer is gone", async () => {
		localStorage.setItem(VOLUNTEER_KEY, "ghost");
		open();
		await screen.findByTestId("hours-join");
		expect(readVolunteerId()).toBeNull();
	});

	it("shows a new volunteer's progress toward confirmed hours, with nothing to print yet", async () => {
		localStorage.setItem(VOLUNTEER_KEY, "v9");
		fake.hours.v9 = hoursRecord("v9", { unlocked: false, code: null, gold_answered: 3, gold_correct: 3, gold_share: 1, counted_ms: 4 * 60_000, hours: 0.07 });
		open();
		const status = await screen.findByTestId("hours-status");
		expect(status).toHaveTextContent("Your hours aren't confirmed yet");
		expect(status).toHaveTextContent("3 of 5 test checks answered so far.");
		expect(status).toHaveTextContent("at least 70% are right");
		expect(screen.getByTestId("hours-time")).toHaveTextContent("4 min");
		expect(screen.queryByTestId("print")).toBeNull();
		expect(screen.queryByText(/ABCD-EFGH-JKLM/)).toBeNull();
	});

	it("tells a careless volunteer their share and the bar, and keeps the record locked", async () => {
		localStorage.setItem(VOLUNTEER_KEY, "v9");
		fake.hours.v9 = hoursRecord("v9", { unlocked: false, code: null, gold_answered: 10, gold_correct: 6, gold_share: 0.6 });
		open();
		const status = await screen.findByTestId("hours-status");
		expect(status).toHaveTextContent("You got 6 of 10 hidden test checks right (60%).");
		expect(status).toHaveTextContent("Hours are confirmed at 70% or more.");
		expect(screen.queryByTestId("print")).toBeNull();
	});

	it("shows confirmed hours, what the checks did and the milestones", async () => {
		localStorage.setItem(VOLUNTEER_KEY, "v9");
		fake.hours.v9 = hoursRecord("v9");
		open();
		expect(await screen.findByTestId("hours-status")).toHaveTextContent("Your hours are confirmed. You got 5 of 6 hidden test checks right (83%)");
		expect(screen.getByTestId("hours-time")).toHaveTextContent("2 min");                       // 28 careful checks at 5 seconds
		expect(screen.getByTestId("hours-care")).toHaveTextContent("93% of your checks looked careful.");
		expect(screen.getByTestId("hours-care")).toHaveTextContent("2 checks took under 1.5 seconds, so they don't count toward your hours.");
		const impact = screen.getByTestId("impact");
		expect(within(impact).getByText("Cases you looked at").nextSibling).toHaveTextContent("12");
		expect(within(impact).getByText("Problems you spotted that others confirmed").nextSibling).toHaveTextContent("3");
		expect(within(impact).getByText("Cases already sent to an expert").nextSibling).toHaveTextContent("1");
		const milestones = within(screen.getByTestId("milestones")).getAllByRole("listitem");
		expect(milestones.map((li) => li.textContent)).toEqual(["10 checksReached", "50 checks20 checks to go", "100 checks70 checks to go"]);
	});

	it("prints a record with the typed name, the code and where to check it, and never sends the name", async () => {
		const user = userEvent.setup();
		const print = vi.spyOn(window, "print").mockImplementation(() => {});
		localStorage.setItem(VOLUNTEER_KEY, "v9");
		fake.hours.v9 = hoursRecord("v9");
		open();
		const record = await screen.findByTestId("record");
		expect(within(record).getByLabelText("blank")).toBeInTheDocument();

		await user.type(screen.getByLabelText("Your full name"), "Jordan Rivera");
		expect(record).toHaveTextContent("VolunteerJordan Rivera");
		expect(record).toHaveTextContent("Nickname on Second LookHeron");
		expect(record).toHaveTextContent("Time volunteered2 min (0.04 hours)");
		expect(record).toHaveTextContent("Checks completed30");
		expect(record).toHaveTextContent("DatesNovember 28, 2026 to November 30, 2026");
		expect(record).toHaveTextContent("Hidden test checks right5 of 6 (83%)");
		expect(record).toHaveTextContent("each check answered with care earns 5 seconds, the median time careful volunteers take, and checks answered in under 1.5 seconds earn nothing.");
		expect(record).toHaveTextContent(`go to ${window.location.origin}/second-look/verify and enter the code ABCD-EFGH-JKLM.`);

		await user.click(screen.getByRole("button", { name: "Print" }));
		expect(print).toHaveBeenCalledTimes(1);
		await waitFor(() => expect(fake.calls.length).toBeGreaterThan(0));
		expect(JSON.stringify(fake.calls)).not.toContain("Jordan");
		print.mockRestore();
	});

	it("offers to try again when the server cannot be reached", async () => {
		const user = userEvent.setup();
		localStorage.setItem(VOLUNTEER_KEY, "v9");
		fake.hours.v9 = hoursRecord("v9");
		fake.failNext["GET /second-look/volunteers/v9/hours"] = 0;
		open();
		expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server.");
		await user.click(screen.getByRole("button", { name: "Try again" }));
		expect(await screen.findByTestId("record")).toBeInTheDocument();
	});
});
