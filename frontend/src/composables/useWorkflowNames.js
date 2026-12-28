import { reactive } from "vue";

import { getWorkflowCard, listWorkflowCards } from "../api/workflows";
import { onSessionReset } from "../utils/apiClient";

// Workflow id -> the name the Workflows grid prints (`card.name`, generated
// names already told apart server-side). Read once per id, and shared: the
// missing-model note and the Replace dialog ask for the same ids.
const names = reactive(new Map());
const asked = new Set();
// The ids asked for in this tick, read together by `readNames`.
let unread = [];
// Up to this many are opened one by one: each open still counts every picture,
// but the grid read finds every workflow's covers too.
const OPEN_AT_MOST = 4;
// A read that lands after a credential change belongs to the old one.
let session = 0;

onSessionReset(() => {
  session += 1;
  names.clear();
  asked.clear();
  unread = [];
});

/** Open one workflow for its name. */
async function readName(id, mine) {
  try {
    const body = await getWorkflowCard(id);
    if (mine === session && body?.card?.name) names.set(id, body.card.name);
  } catch (err) {
    console.warn(`[workflows] could not read the name of workflow ${id}`, err);
  }
}

/** Read the names in `unread`: many from one grid read, the rest one by one. */
async function readNames() {
  const mine = session;
  let ids = unread;
  unread = [];
  if (ids.length > OPEN_AT_MOST) {
    try {
      const { cards } = await listWorkflowCards({
        includeHidden: true,
        includeOneOffs: true,
      });
      if (mine !== session) return;
      // Only the names asked for: another workflow can be renamed before
      // anything asks for it.
      const listed = new Map(cards.map(({ id, name }) => [id, name]));
      for (const id of ids) if (listed.get(id)) names.set(id, listed.get(id));
      ids = ids.filter((id) => !listed.has(id));
    } catch (err) {
      console.warn(`[workflows] could not read ${ids.length} workflow names`, err);
      return;
    }
  }
  for (const id of ids) readName(id, mine);
}

/**
 * The Workflows grid's name for each workflow, read on first ask.
 *
 * `nameOf(id)` is null until the read lands, and stays null when it fails
 * (logged), so a caller always has its own fallback to print.
 */
export function useWorkflowNames() {
  function nameOf(id) {
    if (!id) return null;
    if (!asked.has(id)) {
      asked.add(id);
      if (!unread.length) queueMicrotask(readNames);
      unread.push(id);
    }
    return names.get(id) ?? null;
  }
  return { nameOf };
}
