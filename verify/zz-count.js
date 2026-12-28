// A tag added or removed in the rail (or pasted with Ctrl+V) no longer reloads
// the whole grid (#3332). The grid hears of it through the backend's
// origin-stamped tags_changed event, and refetches only when a tag filter can
// change what it shows: the filter strip's tags, or the hidden-tag filter.
// A descriptions_changed event asks once for the cards on screen it names, never
// for a bulk batch.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { setActivePinia, createPinia } from "pinia";
import { isReactive, ref, toRaw } from "vue";

import { useFilterStore } from "../../stores/useFilterStore.js";
import { useSortStore } from "../../stores/useSortStore.js";
import { useUserPrefsStore } from "../../stores/useUserPrefsStore.js";
import { useWsStore } from "../../stores/useWsStore.js";

const { dedupStoreMock } = vi.hoisted(() => ({
  dedupStoreMock: { scan: { status: "idle" } },
}));
vi.mock("../../stores/useDedupStore.js", () => ({
  useDedupStore: () => dedupStoreMock,
}));

// One seam for every network call: all `src/api/*` modules go through this
// axios instance, so reading its GETs reads the grid's actual queries.
const apiGet = vi.fn();
const apiPost = vi.fn();
const apiPatch = vi.fn();
const apiPut = vi.fn();
const apiDelete = vi.fn();

vi.mock("../../utils/apiClient", async () => {
  const { ref: makeRef, computed: makeComputed } = await import("vue");
  const isAuthenticated = makeRef(true);
  const sessionContext = makeRef({ scope: "ALL" });
  return {
    apiClient: {
      get: (...args) => apiGet(...args),
      post: (...args) => apiPost(...args),
      patch: (...args) => apiPatch(...args),
      put: (...args) => apiPut(...args),
      delete: (...args) => apiDelete(...args),
    },
    activateShareToken: vi.fn(),
    onSessionReset: () => () => {},
    appendShareToken: (url) => url,
    checkLoginStatus: vi.fn(),
    checkSession: vi.fn(),
    isAuthenticated,
    isReadOnly: makeComputed(() => false),
    login: vi.fn(),
    logout: vi.fn(),
    sessionContext,
    setRequestClientId: vi.fn(),
    API_BASE_URL: "/api/v1",
  };
});

vi.mock("vuetify/components", async () => {
  const { vuetifyComponentStubs } = await import("../../testing/vuetifyStubs");
  return vuetifyComponentStubs();
});

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {}, params: {}, path: "/", name: "grid" }),
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    currentRoute: ref({ query: {} }),
  }),
}));

import ImageGrid from "./ImageGrid.vue";

function mountGrid() {
  return mount(ImageGrid, {
    shallow: true,
    global: {
      config: {
        compilerOptions: { isCustomElement: (tag) => tag.startsWith("v-") },
      },
    },
    props: {
      backendUrl: "/api/v1",
      allPicturesId: "ALL",
      unassignedPicturesId: "UNASSIGNED",
      scrapheapPicturesId: "SCRAPHEAP",
      selectedCharacter: "ALL",
      selectedSet: null,
      selectedSetIds: [],
      projectViewMode: "global",
      selectedProjectId: null,
      selectedSort: "DATE",
      selectedDescending: true,
    },
  });
}

const gridQueries = () =>
  apiGet.mock.calls.filter(([url]) => {
    const value = String(url ?? "");
    return (
      value.includes("/pictures/count") || value.includes("/pictures/stream")
    );
  }).length;

beforeEach(() => {
  setActivePinia(createPinia());
  for (const mock of [apiGet, apiPost, apiPatch, apiPut, apiDelete]) {
    mock.mockReset();
  }
  apiGet.mockResolvedValue({ data: { pictures: [], count: 0, total: 0 } });
  apiPost.mockResolvedValue({ data: [] });
  apiPatch.mockResolvedValue({ data: {} });
  vi.useFakeTimers();
});

afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
});


// Not a test of the project: it prints numbers. Lines start with COUNT.
describe("counts", () => {
  const range = (from, to) =>
    Array.from({ length: to - from }, (_, i) => from + i);

  async function openGrid(cards) {
    apiPost.mockImplementation((url, body) =>
      Promise.resolve({
        data: Object.fromEntries(
          (body?.ids ?? []).map((id) => [
            id,
            { thumbnail: `/t/${id}.webp?v=1`, faces: [{ id: `face-${id}` }] },
          ]),
        ),
      }),
    );
    const wrapper = mountGrid();
    await vi.advanceTimersByTimeAsync(3000);
    wrapper.vm.allGridImages = cards;
    await showFrom(wrapper, 0);
    return wrapper;
  }

  // Scroll so that slot `start` is on screen, and let its cards load.
  async function showFrom(wrapper, start) {
    wrapper.vm.visibleStart = start;
    wrapper.vm.visibleEnd = start + 40;
    await wrapper.vm.$nextTick();
    wrapper.vm.updateVisibleThumbnails();
    await vi.advanceTimersByTimeAsync(400);
  }

  const cards = (n) => range(0, n).map((idx) => ({ id: idx + 1, idx }));

  // The metadata reads and the thumbnail requests that `act` sends.
  async function requestsDuring(act) {
    apiGet.mockClear();
    apiPost.mockClear();
    await act();
    await vi.advanceTimersByTimeAsync(400);
    return {
      metadata: apiGet.mock.calls
        .map(([url]) => /^\/pictures\/(\d+)\/metadata/.exec(String(url ?? "")))
        .filter(Boolean)
        .map((match) => Number(match[1])),
      thumbnails: apiPost.mock.calls
        .filter(([url]) => url === "/pictures/thumbnails")
        .map(([, body]) => body.ids.map(Number)),
    };
  }

  let eventKey = 0;
  const describeEvent = (pictureIds) => async () => {
    useWsStore().wsDescriptionUpdate = { key: ++eventKey, pictureIds };
  };


  const say = (...parts) => process.stdout.write(`COUNT ${process.env.ARM} ${parts.join(" ")}\n`);
  const rawList = (wrapper) => toRaw(wrapper.vm.allGridImages).map((row) => toRaw(row));
  const sizes = (sent) => `details ${sent.metadata.length} requests ${sent.thumbnails.length} ids ${sent.thumbnails.map((l) => l.length).join("+") || 0}`;

  it("events", async () => {
    let end = 0;
    for (const [name, pick] of [
      ["1 picture", () => [21]],
      ["2 pictures side by side", () => [21, 22]],
      ["2 pictures at both ends of the window", () => [1, end]],
      ["8 pictures", () => range(1, 9)],
      ["32 pictures", () => range(1, 33)],
      ["1 picture off screen", () => [390]],
    ]) {
      const wrapper = await openGrid(cards(400));
      end = Math.min(400, wrapper.vm.renderEnd);
      const before = rawList(wrapper);
      const sent = await requestsDuring(describeEvent(pick()));
      const after = rawList(wrapper);
      const replaced = after.filter((row, i) => row !== before[i]).length;
      const next = await requestsDuring(() => showFrom(wrapper, 4));
      say(`window ${wrapper.vm.renderStart}-${end} | ${name}: ${sizes(sent)} rows ${replaced} | next scroll step: ${sizes(next)}`);
      wrapper.unmount();
    }
  });

  it("the same held card three times", async () => {
    const [first, second, ...rest] = cards(400);
    const wrapper = await openGrid([first, { ...second, description: "x" }, ...rest]);
    for (let i = 1; i < 4; i += 1) say(`held card, event ${i}: ${sizes(await requestsDuring(describeEvent([2])))}`);
    wrapper.unmount();
  });

  it("sorted by smart score", async () => {
    const wrapper = await openGrid(cards(400));
    useSortStore().selectedSort = "SMART_SCORE";
    await vi.advanceTimersByTimeAsync(3000);
    wrapper.vm.allGridImages = cards(400);
    await showFrom(wrapper, 0);
    for (let i = 1; i < 4; i += 1) say(`smart score, 3 pictures, event ${i}: ${sizes(await requestsDuring(describeEvent([1, 2, 3])))}`);
    wrapper.unmount();
  });

  it("events faster than the answers", async () => {
    const wrapper = await openGrid(cards(400));
    const answer = apiPost.getMockImplementation();
    apiPost.mockImplementation(async (url, body) => {
      const data = await answer(url, body);
      await new Promise((resolve) => setTimeout(resolve, 100));
      return data;
    });
    const sent = await requestsDuring(async () => {
      for (let i = 0; i < 5; i += 1) {
        await describeEvent(range(1 + i * 8, 9 + i * 8))();
        await vi.advanceTimersByTimeAsync(10);
      }
      await vi.advanceTimersByTimeAsync(2000);
    });
    const faces = wrapper.vm.allGridImages.slice(0, 40).filter((row) => row.faces?.length).length;
    say(`5 events of 8, 10 ms apart, answers take 100 ms: ${sizes(sent)} cards with faces ${faces} of 40`);
    wrapper.unmount();
  });

  it("the open stack button", async () => {
    for (const n of [400, 4000]) {
      const wrapper = await openGrid(cards(10));
      let reads = 0;
      wrapper.vm.allGridImages = range(0, n).map((idx) => ({
        get id() {
          if (isReactive(this)) reads += 1;
          return idx + 1;
        },
        idx,
        ...(idx === n - 1 ? { stack_id: 7, stack_count: 3 } : {}),
      }));
      await vi.advanceTimersByTimeAsync(400);
      wrapper.vm.selectedImageIds = [n];
      await wrapper.vm.$nextTick();
      reads = 0;
      wrapper.vm.openSelectedStack();
      say(`open stack button, ${n} rows: ids read through a proxy ${reads}, stack open ${wrapper.vm.isStackExpandedForImage({ stack_id: 7 })}`);
      wrapper.unmount();
    }
  });
});
