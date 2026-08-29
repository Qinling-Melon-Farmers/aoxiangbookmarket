"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");

global.__AOXIANG_COLLECTOR_TEST_MODE__ = true;
global.window = {
  atob,
  location: {
    origin: "https://jwxt.nwpu.edu.cn",
    pathname: "/student/for-std/lesson-search",
  },
};
global.document = { querySelector: () => null };

require(path.join(__dirname, "..", "collector.user.js"));
const hooks = global.__AOXIANG_COLLECTOR_HOOKS__;

assert.equal(hooks.normalizeTermLabel("2025-2026学年第一学期"), "2025-2026-1");
assert.equal(hooks.normalizeTermLabel("2025—2026 第 二 学期"), "2025-2026-2");
assert.equal(hooks.normalizeTermLabel("2025-2026学年春季学期"), "2025-2026-2");
assert.equal(hooks.normalizeTermLabel("2025-2026秋"), "2025-2026-1");
assert.equal(hooks.normalizeTermLabel("2025-2026春"), "2025-2026-2");
const selectizeTerms = hooks.availableTermEntries(
  {
    options: [{ value: "current", textContent: "2026-2027秋" }],
    selectize: {
      options: {
        old: { text: "2025-2026夏" },
        current: { text: "2026-2027秋" },
      },
    },
  },
  { querySelectorAll: () => [] }
);
assert.deepEqual(
  selectizeTerms.map((entry) => entry.key),
  ["2026-2027-1", "2025-2026-3"]
);
const termEntries = [
  "2025-2026-1",
  "2025-2026-2",
  "2025-2026-3",
  "2026-2027-1",
].map((key) => ({ key }));
assert.deepEqual(
  hooks.selectTermWindow(termEntries, termEntries.at(-1).key).terms,
  termEntries.map((entry) => entry.key)
);
assert.throws(
  () => hooks.selectTermWindow(termEntries, "2025-2026-2"),
  /不足三个/
);
assert.equal(hooks.academicTermForDate(new Date(2026, 7, 29)), "2026-2027-1");
assert.equal(hooks.academicTermForDate(new Date(2026, 2, 1)), "2025-2026-2");
assert.equal(hooks.academicTermForDate(new Date(2026, 0, 15)), "2025-2026-1");
assert.equal(hooks.parsePaginationTotal("1-1000 of 5,302"), 5302);
assert.equal(hooks.parsePaginationTotal("第 1 页 共 5302 条"), 5302);
assert.deepEqual(hooks.parsePaginationWindow("1-1,000 of 5,302"), {
  start: 1,
  end: 1000,
  total: 5302,
});
assert.equal(hooks.paginationHasNext("1-1,000 of 5,302"), true);
assert.equal(hooks.paginationHasNext("5,001-5,302 of 5,302"), false);
assert.throws(() => hooks.parsePaginationTotal("第 1 页"), /解析总记录数/);
assert.equal(
  hooks.classifyError(new Error("无法从当前页面识别学期下拉框")),
  "term_control_changed"
);
assert.equal(
  hooks.classifyError(new Error("当前学期之前不足三个可用学期")),
  "term_options_insufficient"
);
assert.equal(
  hooks.classifyError(new Error("当前及此前三个学期并非连续学期")),
  "term_options_noncontiguous"
);
assert.equal(
  hooks.classifyError(new Error("学期切换超时")),
  "term_switch_timeout"
);
assert.equal(
  hooks.areTermsContinuous([
    "2024-2025-1",
    "2024-2025-2",
    "2025-2026-1",
    "2025-2026-2",
  ]),
  true
);
assert.equal(
  hooks.areTermsContinuous([
    "2023-2024-1",
    "2024-2025-1",
    "2025-2026-1",
    "2026-2027-1",
  ]),
  false
);

const nonce = "a".repeat(64);
const config = Buffer.from(
  JSON.stringify({ nonce, callback_url: "http://127.0.0.1:54321/complete" })
)
  .toString("base64url");
assert.equal(hooks.parseTrigger(`#aoxiang-catalog=${config}`).nonce, nonce);
assert.throws(
  () => hooks.parseTrigger("#aoxiang-catalog=eyJub25jZSI6ImJhZCJ9"),
  /nonce/
);

function fakeRow({ externalId = "lesson-1", lessonCode = "U14M11003.01" } = {}) {
  const cells = ["", "", "", "", "", "5.5", "数学与统计学院"].map(
    (textContent) => ({ textContent })
  );
  return {
    querySelector(selector) {
      if (selector === 'input[name="model_id"]') return { value: externalId };
      if (selector === ".lesson-code") return { textContent: lessonCode };
      if (selector === ".course-name") return { textContent: "高等数学" };
      return null;
    },
    querySelectorAll: () => cells,
  };
}

const headers = ["", "", "", "", "", "学分", "开课单位"];
const row = hooks.parseRow(fakeRow(), headers, "2025-2026-1", 0);
assert.equal(row.credit, 5.5);
assert.equal(row.raw_term, "2025-2026-1");
assert.equal(
  hooks.parseRow(fakeRow(), headers, "2025-2026-1", 0, "2025-2026学年秋季学期")
    .raw_term,
  "2025-2026学年秋季学期"
);
assert.match(row.teaching_unit_code, /^name:/);
assert.equal(row.warnings.length, 1);
assert.throws(
  () => hooks.parseRow(fakeRow({ externalId: "" }), headers, "2025-2026-1", 2),
  /第 3 行缺少/
);
assert.throws(
  () => hooks.parseRow(fakeRow(), [...headers, "学分"], "2025-2026-1", 0),
  /语义表头重复：学分/
);
assert.throws(
  () =>
    hooks.parseRow(
      fakeRow(),
      [...headers, "开课院系"],
      "2025-2026-1",
      0
    ),
  /语义表头重复：开课单位\/开课院系/
);
assert.equal(
  hooks.classifyError(new Error("课程表语义表头重复：学分")),
  "course_table_contract_changed"
);

global.window.location.pathname = "/login";
assert.throws(() => hooks.assertStillAuthenticated(), /登录已失效/);
global.window.location.pathname = "/student/for-std/lesson-search";
global.document.querySelector = () => ({ hidden: true });
assert.doesNotThrow(() => hooks.assertStillAuthenticated());

process.stdout.write("collector runtime fixtures passed\n");
