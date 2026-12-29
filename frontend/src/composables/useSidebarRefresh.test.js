// useSidebarRefresh - a refresh asked for before the sidebar exists is owed.
//
// `<v-app>` renders its content inside a Suspense boundary, so on a route whose
// view is an async component the sidebar's template ref is still null when
// App.vue's mounted hook asks for the start-up refresh. That refresh used to be
// dropped on the floor: the shared lists still loaded, so the sidebar showed
// every person by name and never fetched a thumbnail, a count or a share mark.

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { nextTick, ref } from "vue";
import { mount } from "@vue/test-utils";

import { useSidebarRefresh } from "./useSidebarRefresh";

// The stores this composable also nudges, as spies: a refresh that is owed to
// the sidebar must still reach them at once, since the shared lists are what
// put the names on screen in the meantime.
const stores = vi.hoisted(() => ({
  characters: [],
  invalidate: vi.fn(),
  fetchLocked: vi.fn(),
  invalidateScopeCounts: vi.fn(),
  refreshCounts: vi.fn(),
}));
vi.mock("../stores/useEntityListsStore", () => ({
  useEntityListsStore: () => ({
    get characters() {
      return stores.characters;
    },
    invalidate: stores.invalidate,
  }),
}));
vi.mock("../stores/useLockedSetsStore", () => ({
  useLockedSetsStore: () => ({ fetch: stores.fetchLocked }),
}));
vi.mock("../stores/useDedupStore", () => ({
  useDedupStore: () => ({
    invalidateScopeCounts: stores.invalidateScopeCounts,
    refreshCounts: stores.refreshCounts,
  }),
}));

let wrapper;
let sidebarRef;
let api;

beforeEach(() => {
  vi.clearAllMocks();
  stores.characters = [];
  sidebarRef = ref(null);
  wrapper = mount({
    setup() {
      api = useSidebarRefresh({ sidebarRef });
      return () => null;
    },
  });
});

afterEach(() => {
  wrapper.unmount();
});

describe("useSidebarRefresh", () => {
  it("runs a refresh that arrived before the sidebar, once it mounts", async () => {
    api.refreshSidebar({ flashCounts: true });
    api.refreshSidebar();

    // Owing the sidebar does not hold back the stores.
    expect(stores.invalidate).toHaveBeenCalledTimes(2);
    expect(stores.fetchLocked).toHaveBeenCalledTimes(2);
    expect(stores.refreshCounts).toHaveBeenCalledTimes(2);

    const sidebar = { refreshSidebar: vi.fn() };
    sidebarRef.value = sidebar;
    await nextTick();

    // Once, however many were missed, and no option is lost on the way.
    expect(sidebar.refreshSidebar).toHaveBeenCalledTimes(1);
    expect(sidebar.refreshSidebar).toHaveBeenCalledWith({ flashCounts: true });

    // Paid once: a later sidebar instance owes nothing.
    const remounted = { refreshSidebar: vi.fn() };
    sidebarRef.value = remounted;
    await nextTick();
    expect(remounted.refreshSidebar).not.toHaveBeenCalled();
  });

  it("does not refresh a sidebar that missed nothing", async () => {
    const sidebar = { refreshSidebar: vi.fn() };
    sidebarRef.value = sidebar;
    await nextTick();
    expect(sidebar.refreshSidebar).not.toHaveBeenCalled();

    api.refreshSidebar();
    expect(sidebar.refreshSidebar).toHaveBeenCalledTimes(1);
    // The mounted sidebar refetches the shared lists itself; a second
    // invalidation here would read each list twice.
    expect(stores.invalidate).not.toHaveBeenCalled();

    // Delivered directly, so nothing is owed to a later instance.
    const remounted = { refreshSidebar: vi.fn() };
    sidebarRef.value = remounted;
    await nextTick();
    expect(remounted.refreshSidebar).not.toHaveBeenCalled();
  });

  describe("debounced, for events", () => {
    let start;
    let refreshes;

    beforeEach(async () => {
      vi.useFakeTimers();
      refreshes = [];
      sidebarRef.value = {
        refreshSidebar: () => refreshes.push(performance.now() - start),
      };
      await nextTick();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    // One event every 200 ms, then a quiet time. Times count from the first.
    function events(count) {
      start = performance.now();
      refreshes = [];
      for (let i = 0; i < count; i += 1) {
        api.refreshSidebarDebounced();
        vi.advanceTimersByTime(200);
      }
      vi.advanceTimersByTime(5000);
    }

    it("refreshes after each event that comes alone, with few people", () => {
      stores.characters = Array.from({ length: 30 }, (_, id) => ({ id }));
      events(10);
      expect(refreshes).toEqual(
        Array.from({ length: 10 }, (_, i) => 150 + i * 200),
      );
    });

    it("leaves pauses in a long run of events with many people", () => {
      stores.characters = Array.from({ length: 200 }, (_, id) => ({ id }));
      events(10);
      // Three as soon as ever. Then one every 0.8 s on average, and the last
      // event is not lost.
      expect(refreshes).toEqual([150, 350, 550, 950, 1750, 2550]);
    });

    it("lets three through again after a quiet time, not more", () => {
      stores.characters = Array.from({ length: 200 }, (_, id) => ({ id }));
      events(1);
      expect(refreshes).toEqual([150]);
      events(10);
      expect(refreshes).toEqual([150, 350, 550, 950, 1750, 2550]);
    });

    it("does not make a refresh asked for directly wait", () => {
      stores.characters = Array.from({ length: 200 }, (_, id) => ({ id }));
      events(10);
      start = performance.now();
      refreshes = [];
      api.refreshSidebarDebounced();
      api.refreshSidebar();
      expect(refreshes).toEqual([0]);
    });
  });
});
