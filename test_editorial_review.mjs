import assert from "node:assert/strict";
import test from "node:test";
import {reviewFromHash} from "./docs/admin/editorial-review.mjs";
const card = { key: "a".repeat(64), title: "Notizia & ricerca", source_archived: true, output_language: "it", format_code: "1" };
const hash = (choice, extra={}) => "#" + new URLSearchParams({review: card.key, choice, current: card.title, alternative: "La ricerca", ...extra});
test("three choices produce only a draft", () => {
  for (const choice of ["keep", "choose", "custom"]) assert.deepEqual(reviewFromHash(hash(choice), [card]),
    {key: card.key, choice, alternative: "La ricerca"});
});
test("stale title and unknown card fail closed", () => {
  assert.ok(reviewFromHash(hash("choose"), [card, {...card, key: "b".repeat(64)}]).key);
  assert.ok(reviewFromHash(hash("choose"), [{...card, title: "Cambiato"}]).error);
  assert.ok(reviewFromHash(hash("choose"), []).error);
});
test("invalid inputs and normal admin links", () => {
  assert.ok(reviewFromHash(hash("publish"), [card]).error);
  assert.ok(reviewFromHash(hash("custom", {alternative: "Prima\nDopo"}), [card]).error);
  assert.equal(reviewFromHash("#editor", [card]), null);
});
