import { describe as suite, expect, test } from "vitest";
import { describe } from "./api";

suite("describe", () => {
  test("spells out the state", () => {
    expect(describe({ id: "A1", state: "in_transit", updatedAt: 0, depot: "N1" })).toBe("A1 is in transit");
  });
});
