import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useCareTracker } from "./pointerCare";

// The care tracker on its own: what counts as time on the pictures, rests and distance, and that the Guide pauses it.

/** jsdom has no PointerEvent: a mouse event carrying the pointer fields the tracker reads. */
const fire = (type: string, target: Element, x: number, y: number, pointerType = "mouse") => {
	const e = new MouseEvent(type, { bubbles: true, clientX: x, clientY: y });
	Object.defineProperty(e, "pointerType", { value: pointerType });
	target.dispatchEvent(e);
};

let clock = 0;
let pictures: HTMLElement;
let elsewhere: HTMLElement;

beforeEach(() => {
	clock = 0;
	vi.spyOn(performance, "now").mockImplementation(() => clock);
	document.body.innerHTML = '<ul class="sl-slices"><li><img alt="" /></li></ul><button>Looks right</button>';
	pictures = document.querySelector("img")!;
	elsewhere = document.querySelector("button")!;
});
afterEach(() => vi.restoreAllMocks());

describe("useCareTracker", () => {
	it("counts nothing before the pictures have loaded", () => {
		const { result } = renderHook(() => useCareTracker());
		fire("pointermove", pictures, 0, 0);
		clock = 500;
		fire("pointermove", pictures, 300, 400);
		result.current.start();
		expect(result.current.read("button")).toEqual({ on_images_ms: 0, travel_px: 0, pauses: 0, input: "keyboard" });
	});

	it("leaves out the time and movement while the Guide is open", () => {
		const { result } = renderHook(() => useCareTracker());
		result.current.start();
		clock = 100; fire("pointermove", pictures, 0, 0);
		clock = 400; result.current.pause();                         // 300 ms on the pictures so far
		clock = 500; fire("pointermove", elsewhere, 900, 900);      // inside the Guide: ignored
		clock = 1000; result.current.resume();
		clock = 1100; fire("pointermove", pictures, 10, 0);
		clock = 1150; fire("pointermove", pictures, 40, 40);        // 50 px
		clock = 1300; fire("pointerdown", pictures, 40, 40, "touch");
		expect(result.current.read("button")).toEqual({ on_images_ms: 500, travel_px: 50, pauses: 0, input: "touch" });
	});

	it("calls an answer from the 1-2-3 keys a keyboard answer, and a button answer long after a click too", () => {
		const { result } = renderHook(() => useCareTracker());
		result.current.start();
		fire("pointerdown", elsewhere, 0, 0, "pen");
		expect(result.current.read("keys").input).toBe("keyboard");
		expect(result.current.read("button").input).toBe("pen");
		clock = 5000;                                               // Enter on a focused button, much later
		expect(result.current.read("button").input).toBe("keyboard");
	});

	it("starts each check from zero", () => {
		const { result } = renderHook(() => useCareTracker());
		result.current.start();
		fire("pointermove", pictures, 0, 0);
		clock = 400; fire("pointermove", pictures, 0, 100);
		expect(result.current.read("keys")).toMatchObject({ travel_px: 100, pauses: 1, on_images_ms: 400 });
		result.current.start();
		expect(result.current.read("keys")).toMatchObject({ travel_px: 0, pauses: 0, on_images_ms: 0 });
	});
});
