import { test } from "node:test";
import assert from "node:assert/strict";
import { updateReviews } from "../src/localReviews.js";

test("reviews appear once per episode and check, newest 25 only", () => {
  let state = { active: new Set(), events: [] };
  const row = { id: "a", review: "review", sent: 100, received: 1, rate_review: "review", rate: 15000 };
  const poll = (time, connections) => { state = updateReviews(state, { time, connections }); };
  poll(1, [row]);
  poll(2, [row]);
  assert.equal(state.events.length, 2);
  poll(3, []);
  poll(4, [row]);
  assert.equal(state.events.length, 4);
  poll(5, Array.from({length: 30}, (_, id) => ({ ...row, id })));
  assert.equal(state.events.length, 25);
  assert.equal(state.events[24].time, 5);
});
