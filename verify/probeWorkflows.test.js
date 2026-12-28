// A reviewer's probe: two screens at once, a screen closed during a request,
// a failed re-read, a session reset. Not part of the branch.
// @vitest-environment jsdom

import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { effectScope } from "vue";

const listWorkflowCards = vi.fn();
vi.mock("../api/workflows", async (original) => ({
  ...(await original()),
  listWorkflowCards: (...args) => listWorkflowCards(...args),
}));

import { useWorkflowsStore } from "./useWorkflowsStore";
import { notifySessionReset } from "../utils/apiClient";

const answer = (...ids) => ({
  cards: ids.map((id) => ({ id, name: id })),
  one_offs: 0,
  hidden: 0,
});
const settle = () => new Promise((resolve) => setTimeout(resolve));
function screen(store) {
  const scope = effectScope();
  scope.run(() => store.followCards());
  return scope;
}
/** A request that lands when told to. */
function held() {
  let land;
  let fail;
  listWorkflowCards.mockImplementationOnce(
    () =>
      new Promise((resolve, reject) => {
        land = (...ids) => resolve(answer(...ids));
        fail = () => reject(new Error("boom"));
      }),
  );
  return { land: (...ids) => land(...ids), fail: () => fail() };
}

let store;
beforeEach(async () => {
  setActivePinia(createPinia());
  listWorkflowCards.mockReset();
  listWorkflowCards.mockImplementation(async () => answer("old"));
  store = useWorkflowsStore();
  await store.fetchCards();
  listWorkflowCards.mockClear();
});
const ids = () => store.cards.map((card) => card.id);

describe("probe", () => {
  it("two screens: one closes, a change is still read, once", async () => {
    const first = screen(store);
    screen(store);
    first.stop();
    listWorkflowCards.mockImplementation(async () => answer("new"));
    store.onWorkflowsChanged({ reason: "pictures" });
    await settle();
    expect(listWorkflowCards).toHaveBeenCalledTimes(1);
    expect(ids()).toEqual(["new"]);
  });

  it("a change during a request: the late old answer never lands", async () => {
    screen(store);
    const one = held();
    store.onWorkflowsChanged({ reason: "pictures" });
    const two = held();
    store.onWorkflowsChanged({ reason: "pictures" });
    expect(listWorkflowCards).toHaveBeenCalledTimes(2);
    two.land("second");
    await settle();
    one.land("first");
    await settle();
    expect(ids()).toEqual(["second"]);
    expect(store.stale).toBe(false);
    expect(store.loading).toBe(false);
  });

  it("a screen closed during a request, a change after it: next visit reads once", async () => {
    const view = screen(store);
    const one = held();
    store.onWorkflowsChanged({ reason: "pictures" });
    view.stop();
    store.onWorkflowsChanged({ reason: "pictures" });
    expect(store.loading).toBe(false);
    one.land("before");
    await settle();
    expect(ids()).toEqual(["old"]);
    expect(store.stale).toBe(true);
    listWorkflowCards.mockClear();
    listWorkflowCards.mockImplementation(async () => answer("new"));
    screen(store);
    store.fetchCards(); // the screen's own `onMounted`
    await settle();
    expect(listWorkflowCards).toHaveBeenCalledTimes(1);
    expect(ids()).toEqual(["new"]);
  });

  it("a screen closed during a request with no change after it: the answer lands", async () => {
    const view = screen(store);
    const one = held();
    store.onWorkflowsChanged({ reason: "pictures" });
    view.stop();
    one.land("fresh");
    await settle();
    expect(ids()).toEqual(["fresh"]);
    expect(store.stale).toBe(false);
  });

  it("a failed re-read stays marked and the next change or visit reads again", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    const view = screen(store);
    const one = held();
    store.onWorkflowsChanged({ reason: "pictures" });
    one.fail();
    await settle();
    expect(store.stale).toBe(true);
    expect(store.error).not.toBe("");
    expect(ids()).toEqual(["old"]);
    view.stop();
    listWorkflowCards.mockImplementation(async () => answer("new"));
    screen(store);
    await settle();
    expect(ids()).toEqual(["new"]);
    expect(store.stale).toBe(false);
    expect(store.error).toBe("");
  });

  it("a session reset forgets the mark", async () => {
    store.onWorkflowsChanged({ reason: "pictures" });
    expect(store.stale).toBe(true);
    notifySessionReset();
    expect(store.stale).toBe(false);
    expect(ids()).toEqual([]);
    listWorkflowCards.mockClear();
    screen(store);
    await settle();
    expect(listWorkflowCards).not.toHaveBeenCalled();
  });

  it("a renamed selection follows with the screen closed", async () => {
    store.select("old");
    store.onWorkflowsChanged({ reason: "regrouped", renamed: { old: "heir" } });
    await settle();
    expect(store.selectedKeys).toEqual(["heir"]);
    expect(listWorkflowCards).not.toHaveBeenCalled();
  });
});
