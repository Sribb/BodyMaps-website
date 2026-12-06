import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { type SlFake, makeSlFake, verifiedRecord } from "../test/secondLookFakeServer";
import SecondLookVerifyPage from "./SecondLookVerifyPage";

// No AuthProvider: the page is public and must work for a counselor with no account.

let fake: SlFake;

const open = (url = "/second-look/verify") =>
	render(
		<MemoryRouter initialEntries={[url]}>
			<Routes>
				<Route path="/second-look/verify" element={<SecondLookVerifyPage />} />
			</Routes>
		</MemoryRouter>,
	);

beforeEach(() => {
	fake = makeSlFake();
	fake.install();
	fake.verified.ABCDEFGHJKLM = verifiedRecord();
});

describe("checking a printed record", () => {
	it("checks a typed code, however it is spaced or cased, and shows the record", async () => {
		const user = userEvent.setup();
		open();
		await user.type(screen.getByLabelText("Code from the bottom of the record"), " abcd efgh jklm ");
		await user.click(screen.getByRole("button", { name: "Check" }));
		const found = await screen.findByTestId("verify-found");
		expect(found).toHaveTextContent("This record is real and its hours are confirmed.");
		expect(found).toHaveTextContent("CodeABCD-EFGH-JKLM");
		expect(found).toHaveTextContent("Nickname on Second LookHeron");
		expect(found).toHaveTextContent("Time volunteered2 min (0.04 hours)");
		expect(found).toHaveTextContent("Checks completed30 (28 count toward hours)");
		expect(found).toHaveTextContent("Each check answered with care earns 5 seconds");
		expect(found).toHaveTextContent("DatesNovember 28, 2026 to November 30, 2026");
		expect(fake.calls.map((c) => c.path)).toEqual(["/second-look/verify/ABCDEFGHJKLM"]);
	});

	it("checks the code in the link straight away", async () => {
		open("/second-look/verify?code=ABCD-EFGH-JKLM");
		expect(await screen.findByTestId("verify-found")).toHaveTextContent("This record is real");
		expect(screen.getByLabelText("Code from the bottom of the record")).toHaveValue("ABCD-EFGH-JKLM");
	});

	it("says when no record has the code", async () => {
		const user = userEvent.setup();
		open();
		await user.type(screen.getByLabelText("Code from the bottom of the record"), "ZZZZ-ZZZZ-ZZZZ");
		await user.click(screen.getByRole("button", { name: "Check" }));
		expect(await screen.findByTestId("verify-missing")).toHaveTextContent("No record matches this code.");
		expect(screen.queryByTestId("verify-found")).toBeNull();
	});

	it("says plainly when a real record's hours are not confirmed", async () => {
		fake.verified.ABCDEFGHJKLM = verifiedRecord({ unlocked: false });
		open("/second-look/verify?code=ABCD-EFGH-JKLM");
		const found = await screen.findByTestId("verify-found");
		expect(found).toHaveTextContent("This code is real, but the hours aren't confirmed right now.");
		expect(found).toHaveTextContent("Fewer than 70% of this volunteer's answers on the hidden test checks are right");
		expect(found).not.toHaveTextContent("hours are confirmed.");
	});

	it("asks for a code instead of sending an empty one, and shows the server's words when it says slow down", async () => {
		const user = userEvent.setup();
		open();
		await user.click(screen.getByRole("button", { name: "Check" }));
		expect(screen.getByRole("alert")).toHaveTextContent("Type the code from the bottom of the record.");
		expect(fake.calls).toEqual([]);

		fake.failNext["GET /second-look/verify/ABCD-EFGH-JKLM"] = { status: 429, reason: "rate_limited" };
		await user.type(screen.getByLabelText("Code from the bottom of the record"), "ABCD-EFGH-JKLM");
		await user.click(screen.getByRole("button", { name: "Check" }));
		expect(await screen.findByRole("alert")).toHaveTextContent("Server said no.");
	});
});
