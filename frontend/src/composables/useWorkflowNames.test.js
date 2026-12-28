// The names of workflows, read once and shared, and never across a credential.

import { beforeEach, describe, it, expect, vi } from "vitest";
import { flushPromises } from "@vue/test-utils";

const getWorkflowCard = vi.fn();
const listWorkflowCards = vi.fn();
vi.mock("../api/workflows", () => ({
  getWorkflowCard: (...args) => getWorkflowCard(...args),
  listWorkflowCards: (...args) => listWorkflowCards(...args),
}));

import { useWorkflowNames } from "./useWorkflowNames";
import { notifySessionReset } from "../utils/apiClient";

const { nameOf } = useWorkflowNames();
const many = Array.from({ length: 12 }, (_, i) => `auto:${i}`);

beforeEach(() => {
  notifySessionReset();
  getWorkflowCard.mockReset();
  getWorkflowCard.mockImplementation(async (id) => ({ card: { name: `Opened ${id}` } }));
  listWorkflowCards.mockReset();
  listWorkflowCards.mockImplementation(async () => ({
    cards: many.map((id) => ({ id, name: `Listed ${id}` })),
  }));
});

describe("useWorkflowNames", () => {
  it("drops a read that lands after a session reset", async () => {
    let release;
    getWorkflowCard.mockImplementation(
      () => new Promise((resolve) => (release = () => resolve({ card: { name: "Old name" } }))),
    );
    expect(nameOf("auto:late")).toBeNull();
    await flushPromises();
    notifySessionReset();
    release();
    await flushPromises();
    getWorkflowCard.mockImplementation(() => new Promise(() => {}));
    expect(nameOf("auto:late")).toBeNull();
  });

  it("reads one workflow for one name", async () => {
    expect(nameOf("auto:one")).toBeNull();
    await flushPromises();
    expect(nameOf("auto:one")).toBe("Opened auto:one");
    expect(getWorkflowCard).toHaveBeenCalledTimes(1);
    expect(listWorkflowCards).not.toHaveBeenCalled();
  });

  it("reads the grid once for many names, with every card it can list", async () => {
    for (const id of many) expect(nameOf(id)).toBeNull();
    await flushPromises();
    expect(many.map(nameOf)).toEqual(many.map((id) => `Listed ${id}`));
    expect(listWorkflowCards.mock.calls).toEqual([
      [{ includeHidden: true, includeOneOffs: true }],
    ]);
    expect(getWorkflowCard).not.toHaveBeenCalled();
  });

  it("opens only the workflows the grid does not list", async () => {
    for (const id of [...many, "auto:unlisted"]) nameOf(id);
    await flushPromises();
    expect(nameOf("auto:unlisted")).toBe("Opened auto:unlisted");
    expect(getWorkflowCard.mock.calls).toEqual([["auto:unlisted"]]);
    expect(listWorkflowCards).toHaveBeenCalledTimes(1);
  });

  it("reads a name when it is first asked for, not from an older grid read", async () => {
    const [later, ...first] = many;
    for (const id of first) nameOf(id);
    await flushPromises();
    expect(nameOf(later)).toBeNull();
    await flushPromises();
    expect(nameOf(later)).toBe(`Opened ${later}`);
    expect(getWorkflowCard.mock.calls).toEqual([[later]]);
  });

  it("drops a grid read that lands after a session reset", async () => {
    let release;
    listWorkflowCards.mockImplementationOnce(
      () => new Promise((resolve) => (release = resolve)),
    );
    for (const id of [...many, "auto:unlisted"]) nameOf(id);
    await flushPromises();
    notifySessionReset();
    release({ cards: many.map((id) => ({ id, name: "Old name" })) });
    await flushPromises();
    expect(getWorkflowCard).not.toHaveBeenCalled();
    for (const id of many) nameOf(id);
    await flushPromises();
    expect(nameOf(many[0])).toBe(`Listed ${many[0]}`);
  });

  it("leaves the names out, and asks no more, when the grid cannot be read", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    listWorkflowCards.mockRejectedValue(new Error("boom"));
    for (const id of many) nameOf(id);
    await flushPromises();
    expect(many.map(nameOf)).toEqual(many.map(() => null));
    expect(listWorkflowCards).toHaveBeenCalledTimes(1);
    expect(getWorkflowCard).not.toHaveBeenCalled();
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});
