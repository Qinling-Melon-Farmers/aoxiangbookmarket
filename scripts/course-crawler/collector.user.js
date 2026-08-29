// ==UserScript==
// @name         翱翔书库课程目录采集器
// @namespace    https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket
// @version      1.1.1
// @description  经一次性 nonce 触发，仅导出全校开课课程目录
// @match        https://jwxt.nwpu.edu.cn/student/for-std/lesson-search*
// @run-at       document-idle
// @grant        GM_download
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_deleteValue
// @grant        GM_listValues
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// ==/UserScript==

(function () {
  "use strict";

  const TRIGGER_PREFIX = "#aoxiang-catalog=";
  const MIN_DELAY_MS = 2000;
  const MAX_DELAY_MS = 3000;

  if (globalThis.__AOXIANG_COLLECTOR_TEST_MODE__) {
    globalThis.__AOXIANG_COLLECTOR_HOOKS__ = {
      areTermsContinuous,
      academicTermForDate,
      availableTermEntries,
      assertStillAuthenticated,
      classifyError,
      normalizeTermLabel,
      parsePaginationTotal,
      parsePaginationWindow,
      paginationHasNext,
      parseRow,
      parseTrigger,
      selectTermWindow,
      stableNameSourceCode,
    };
    return;
  }

  const fragment = window.location.hash;
  if (!fragment.startsWith(TRIGGER_PREFIX)) return;

  let config;
  try {
    config = parseTrigger(fragment);
    // nonce 只用于本次启动，解析成功后立即从地址栏移除，刷新页面不会重复运行。
    clearTrigger();
    document.title = `${document.title} [翱翔采集:${config.nonce.slice(0, 12)}]`;
  } catch (error) {
    clearTrigger();
    window.alert(`课程目录采集未启动：${error.message}`);
    return;
  }

  function parseTrigger(value) {
    if (!value.startsWith(TRIGGER_PREFIX)) throw new Error("缺少一次性采集触发器");
    const parsed = JSON.parse(decodeBase64Url(value.slice(TRIGGER_PREFIX.length)));
    if (!/^[a-f0-9]{32,128}$/i.test(parsed.nonce || "")) {
      throw new Error("一次性 nonce 无效");
    }
    if (!/^http:\/\/127\.0\.0\.1:\d+\/complete$/.test(parsed.callback_url || "")) {
      throw new Error("完成回调必须是本机一次性控制器地址");
    }
    return parsed;
  }

  run(config).catch(async (error) => {
    clearTrigger();
    try {
      await notifyController(
        `${config.callback_url}?nonce=${encodeURIComponent(config.nonce)}` +
        `&status=failed&error_code=${encodeURIComponent(classifyError(error))}`
      );
    } catch (_callbackError) {
      // 本机控制器不可达时只在当前页提示，不向其他地址发送错误。
    }
    window.alert(`课程目录采集已停止：${error.message}`);
  });

  async function run(options) {
    assertStillAuthenticated();
    await purgeExpiredCheckpoints();
    const checkpointKey = `aoxiang-checkpoint-${options.nonce}`;
    const storedCheckpoint = await GM_getValue(checkpointKey, null);
    const terms = storedCheckpoint
      ? termsFromCheckpoint(storedCheckpoint, options.nonce)
      : await discoverTerms(options);
    const checkpoint = await loadCheckpoint(checkpointKey, options.nonce, terms);
    const records = checkpoint.records;
    const completedTerms = new Set(checkpoint.completed_terms);
    await saveCheckpoint(checkpointKey, options.nonce, terms, completedTerms, records);
    await notifyTermPlan(
      options.callback_url,
      options.nonce,
      options.current_term || terms.at(-1),
      terms,
      options.available_term_count || terms.length
    );
    await notifyProgress(options.callback_url, options.nonce, null, records.length, "started");
    const capturedKeys = new Set(
      records.map((record) => `${record.term}\u0000${record.external_id}`)
    );
    for (const term of terms) {
      if (completedTerms.has(term)) continue;
      const rawTerm = await selectTerm(term);
      await selectLargestPageSize();
      const expectedTermRecords = paginationTotal();
      let hasNext = true;
      while (hasNext) {
        await waitForTable("分页后的课程表");
        assertStillAuthenticated();
        const pageRecords = parseTable(term, rawTerm);
        for (const record of pageRecords) {
          const recordKey = `${record.term}\u0000${record.external_id}`;
          if (capturedKeys.has(recordKey)) continue;
          records.push(record);
          if (records.length > 100000) {
            throw new Error("采集记录超过协议上限 100000 条");
          }
          capturedKeys.add(recordKey);
        }
        await saveCheckpoint(checkpointKey, options.nonce, terms, completedTerms, records);
        await notifyProgress(
          options.callback_url,
          options.nonce,
          term,
          records.length,
          "capture"
        );
        hasNext = await moveToNextPage();
      }
      if (!records.some((record) => record.term === term)) {
        throw new Error(`学期 ${term} 未采集到任何课程记录`);
      }
      const actualTermRecords = records.filter((record) => record.term === term).length;
      if (actualTermRecords !== expectedTermRecords) {
        throw new Error(
          `学期 ${term} 完整性校验失败：分页总数 ${expectedTermRecords}，` +
            `去重后记录 ${actualTermRecords}`
        );
      }
      completedTerms.add(term);
      await saveCheckpoint(checkpointKey, options.nonce, terms, completedTerms, records);
      await notifyProgress(
        options.callback_url,
        options.nonce,
        term,
        records.length,
        "term_completed"
      );
    }
    const payload = {
      schema_version: "nwpu-capture-v1",
      source: "nwpu_jwxt",
      exported_at: new Date().toISOString(),
      terms,
      records: deduplicate(records),
    };
    const filename = `nwpu-capture-${options.nonce.slice(0, 12)}-${Date.now()}.json`;
    await downloadJson(payload, filename);
    await GM_deleteValue(checkpointKey);
    clearTrigger();
    await notifyController(
      `${options.callback_url}?nonce=${encodeURIComponent(options.nonce)}` +
      `&status=completed&filename=${encodeURIComponent(filename)}`
    );
  }

  async function discoverTerms(options) {
    const control = document.querySelector(".selectize-control.semester");
    const select = control?.previousElementSibling || document.querySelector("select[name*=semester]");
    if (!(select instanceof HTMLSelectElement)) {
      throw new Error("无法从当前页面识别学期下拉框");
    }
    const entries = availableTermEntries(select, control)
      .sort((left, right) => termOrder(left.key) - termOrder(right.key));
    const currentTerm = academicTermForDate(new Date());
    if (!entries.some((entry) => entry.key === currentTerm)) {
      throw new Error(`按本机日期推导的当前学期 ${currentTerm} 不在教务下拉框中`);
    }
    const { terms, currentIndex } = selectTermWindow(entries, currentTerm);
    options.current_term = currentTerm;
    options.available_term_count = entries.length;
    await notifyProgress(
      options.callback_url,
      options.nonce,
      currentTerm,
      Math.max(0, currentIndex),
      "term_discovery"
    );
    return terms;
  }

  function selectTermWindow(entries, currentTerm) {
    const currentIndex = entries.findIndex((entry) => entry.key === currentTerm);
    if (currentIndex < 3) {
      throw new Error(
        "当前学期之前不足三个可用学期" +
          `（当前=${currentTerm}，位置=${currentIndex}，总数=${entries.length}，` +
          `范围=${entries[0]?.key || "空"}..${entries.at(-1)?.key || "空"}）`
      );
    }
    const terms = entries.slice(currentIndex - 3, currentIndex + 1).map((entry) => entry.key);
    if (new Set(terms).size !== 4) throw new Error("学期下拉框存在重复或无效值");
    if (!areTermsContinuous(terms)) throw new Error("当前及此前三个学期并非连续学期");
    return { terms, currentIndex };
  }

  function academicTermForDate(value) {
    if (!(value instanceof Date) || Number.isNaN(value.getTime())) {
      throw new Error("无法从本机日期推导当前学期");
    }
    const year = value.getFullYear();
    const month = value.getMonth() + 1;
    if (month >= 8) return `${year}-${year + 1}-1`;
    if (month === 1) return `${year - 1}-${year}-1`;
    return `${year - 1}-${year}-2`;
  }

  function termsFromCheckpoint(checkpoint, nonce) {
    if (checkpoint?.nonce !== nonce || !Array.isArray(checkpoint.terms)) {
      throw new Error("断点 nonce 或四学期范围不匹配，已拒绝混用");
    }
    const terms = checkpoint.terms;
    if (terms.length !== 4 || new Set(terms).size !== 4 || !areTermsContinuous(terms)) {
      throw new Error("断点中的四学期范围无效，已拒绝恢复");
    }
    const control = document.querySelector(".selectize-control.semester");
    const select = control?.previousElementSibling || document.querySelector("select[name*=semester]");
    if (!(select instanceof HTMLSelectElement)) {
      throw new Error("无法从当前页面验证断点学期范围");
    }
    const availableTerms = new Set(
      availableTermEntries(select, control).map((entry) => entry.key)
    );
    if (terms.some((term) => !availableTerms.has(term))) {
      throw new Error("断点学期已不在当前教务下拉框中，已拒绝恢复");
    }
    return terms;
  }

  function termOrder(term) {
    const [start, , semester] = term.split("-").map(Number);
    return start * 10 + semester;
  }

  function availableTermEntries(select, control) {
    const byTerm = new Map();
    const add = (value, label) => {
      const text = clean(label);
      const key = normalizeTermLabel(text);
      if (!key) return;
      const entry = { key, text, value: String(value ?? "") };
      const existing = byTerm.get(key);
      if (!existing || (!existing.value && entry.value)) byTerm.set(key, entry);
    };
    for (const option of Array.from(select.options || [])) {
      add(option.value, option.textContent);
    }
    for (const [value, option] of Object.entries(select.selectize?.options || {})) {
      add(value, option?.text ?? option?.label);
    }
    for (const option of control?.querySelectorAll?.(
      ".selectize-dropdown-content [data-value]"
    ) || []) {
      add(option.getAttribute("data-value"), option.textContent);
    }
    return Array.from(byTerm.values());
  }

  function selectedTermKey(select, control, entries = availableTermEntries(select, control)) {
    const selectedValue = String(select.selectize?.getValue?.() ?? select.value ?? "");
    const byValue = entries.find((entry) => entry.value === selectedValue);
    if (byValue) return byValue.key;
    const selectedOption = Array.from(select.options || []).find((option) => option.selected);
    const byOption = normalizeTermLabel(selectedOption?.textContent);
    if (byOption) return byOption;
    const selectedNode = control?.querySelector?.(
      ".selectize-input [data-value], .selectize-input .item"
    );
    return normalizeTermLabel(selectedNode?.textContent);
  }

  function normalizeTermLabel(label) {
    const text = clean(label).normalize("NFKC");
    const direct = text.match(/(\d{4})\s*[-—至]\s*(\d{4})\s*[-第]?\s*([123])(?:学期)?/);
    if (direct) return `${direct[1]}-${direct[2]}-${direct[3]}`;
    const chinese = text.match(/(\d{4})\s*[-—至]\s*(\d{4}).*第?\s*([一二三])\s*学期/);
    if (chinese) {
      const semester = { 一: "1", 二: "2", 三: "3" }[chinese[3]];
      return `${chinese[1]}-${chinese[2]}-${semester}`;
    }
    const seasonal = text.match(
      /(\d{4})\s*[-—至]\s*(\d{4}).*(秋|春|夏|短)(?:季|学期)?/
    );
    if (!seasonal) return null;
    const semester = { 秋: "1", 春: "2", 夏: "3", 短: "3" }[seasonal[3]];
    return `${seasonal[1]}-${seasonal[2]}-${semester}`;
  }

  function areTermsContinuous(terms) {
    return terms.slice(1).every((term, index) => {
      const previous = terms[index].split("-").map(Number);
      const current = term.split("-").map(Number);
      const sameYearNext = current[0] === previous[0] && current[2] === previous[2] + 1;
      const nextYearFirst =
        current[0] === previous[0] + 1 &&
        current[2] === 1 &&
        [2, 3].includes(previous[2]);
      return sameYearNext || nextYearFirst;
    });
  }

  async function loadCheckpoint(key, nonce, terms) {
    const value = await GM_getValue(key, null);
    if (!value) return { records: [], completed_terms: [] };
    if (value.nonce !== nonce || JSON.stringify(value.terms) !== JSON.stringify(terms)) {
      throw new Error("断点 nonce 或四学期范围不匹配，已拒绝混用");
    }
    return {
      records: Array.isArray(value.records) ? value.records : [],
      completed_terms: Array.isArray(value.completed_terms) ? value.completed_terms : [],
    };
  }

  function saveCheckpoint(key, nonce, terms, completedTerms, records) {
    return GM_setValue(key, {
      nonce,
      terms,
      created_at: Date.now(),
      completed_terms: Array.from(completedTerms),
      records,
    });
  }

  async function purgeExpiredCheckpoints() {
    const keys = await GM_listValues();
    const cutoff = Date.now() - 24 * 60 * 60 * 1000;
    for (const key of keys.filter((value) => value.startsWith("aoxiang-checkpoint-"))) {
      const value = await GM_getValue(key, null);
      if (!value?.created_at || value.created_at < cutoff) await GM_deleteValue(key);
    }
  }

  function parseTable(term, rawTerm) {
    const table = document.querySelector("#table");
    if (!table) throw new Error("未找到全校开课表格");
    const headers = Array.from(table.querySelectorAll("thead th")).map((cell) =>
      clean(cell.textContent)
    );
    const rows = Array.from(table.querySelectorAll("tbody tr"));
    if (!rows.length) throw new Error(`学期 ${term} 的课程表没有数据行`);
    return rows.map((row, index) => parseRow(row, headers, term, index, rawTerm));
  }

  function parseRow(row, headers, term, rowIndex = 0, rawTerm = term) {
    const externalId = row.querySelector('input[name="model_id"]')?.value?.trim();
    const lessonCode = clean(row.querySelector(".lesson-code")?.textContent);
    const courseName = clean(row.querySelector(".course-name")?.textContent);
    if (!externalId || !lessonCode || !courseName) {
      throw new Error(`学期 ${term} 第 ${rowIndex + 1} 行缺少教学班ID、代码或课程名`);
    }
    let unitCode = optionalText(
      cellByHeader(row, headers, ["开课单位代码", "院系代码"])
    );
    const unitName = optionalText(
      cellByHeader(row, headers, ["开课单位", "开课院系"])
    );
    const warnings = [];
    if (!unitCode && unitName) {
      unitCode = stableNameSourceCode(unitName);
      warnings.push("开课单位缺少代码，已使用规范化名称生成稳定来源键");
    } else if (unitCode && !unitName) {
      unitCode = null;
      warnings.push("开课单位仅有代码而缺少名称，已保持单位为空");
    }
    return {
      external_id: externalId,
      lesson_code: lessonCode,
      course_code: lessonCode.replace(/\.\d+$/, "").toUpperCase(),
      course_name: courseName,
      term,
      raw_term: clean(rawTerm),
      credit: parseOptionalNumber(creditCellValue(row, headers, warnings)),
      teaching_unit_code: unitCode,
      teaching_unit_name: unitCode ? unitName : null,
      textbooks: [],
      warnings,
    };
  }

  async function selectTerm(term) {
    const control = document.querySelector(".selectize-control.semester");
    const select = control?.previousElementSibling || document.querySelector("select[name*=semester]");
    if (select instanceof HTMLSelectElement) {
      const beforeFingerprint = tableFingerprint();
      const entries = availableTermEntries(select, control);
      const option = entries.find((item) => item.key === term);
      if (!option) throw new Error(`页面中不存在学期 ${term}`);
      if (selectedTermKey(select, control, entries) === term) {
        await waitForTable("当前学期课程表");
        return option.text;
      }
      if (select.selectize) {
        select.selectize.setValue(option.value);
      } else {
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      await waitJitter();
      try {
        await waitUntil(() => {
          return (
            selectedTermKey(select, control) === term &&
            tableFingerprint() !== beforeFingerprint
          );
        }, 20000);
      } catch (_error) {
        throw new Error(
          `学期切换超时（目标=${term}，当前=${selectedTermKey(select, control) || "未知"}，` +
            `表格已变化=${tableFingerprint() !== beforeFingerprint}）`
        );
      }
      await waitForTable("切换学期后的课程表");
      return option.text;
    } else {
      throw new Error("无法识别学期控件，页面结构可能已变化");
    }
  }

  async function selectLargestPageSize() {
    const pageConfig = document.querySelector(".page-config");
    const toggle = pageConfig?.querySelector(".dropdown-toggle");
    if (!pageConfig || !toggle) {
      throw new Error("未找到课程表每页数量控件，页面结构可能已变化");
    }
    const option = document.querySelector('.page-config .dropdown-menu a[value="1000"]');
    if (!option) {
      throw new Error("课程表不再提供每页 1000 条选项，已拒绝静默截断");
    }
    toggle.click();
    await wait(250);
    option.click();
    await waitJitter();
    await waitForTable("每页数量切换后的课程表");
    try {
      await waitUntil(() => {
        const paginator = document.querySelector(".semi-auto-table-paginator");
        if (!paginator) return false;
        const page = parsePaginationWindow(paginator.textContent);
        const expected = Math.min(1000, page.total);
        const rowCount = document.querySelectorAll(
          '#table input[name="model_id"]'
        ).length;
        return page.end - page.start + 1 === expected && rowCount === expected;
      }, 20000, "等待每页 1000 条状态更新超时");
    } catch (_error) {
      const paginatorText = clean(
        document.querySelector(".semi-auto-table-paginator")?.textContent
      );
      throw new Error(`等待每页 1000 条状态更新超时（当前范围=${paginatorText}）`);
    }
  }

  async function moveToNextPage() {
    const paginator = document.querySelector(".semi-auto-table-paginator");
    if (!paginator) {
      throw new Error("未找到课程表分页器，已拒绝把当前页误判为完整学期");
    }
    if (!paginationHasNext(paginator.textContent)) return false;
    const icon = paginator.querySelector(".fa-angle-right");
    if (!icon) {
      throw new Error("课程表分页器缺少下一页控件，页面结构可能已变化");
    }
    const button = icon?.closest("button");
    if (
      !button
    ) {
      throw new Error("课程表下一页图标未关联按钮，页面结构可能已变化");
    }
    if (
      button.disabled ||
      button.getAttribute("aria-disabled") === "true" ||
      button.classList.contains("disabled") ||
      button.parentElement?.classList.contains("disabled")
    ) return false;
    const before = tableFingerprint();
    button.click();
    await waitJitter();
    await waitUntil(
      () => tableFingerprint() !== before,
      15000,
      "等待课程表翻页超时"
    );
    return true;
  }

  function paginationTotal() {
    const paginator = document.querySelector(".semi-auto-table-paginator");
    if (!paginator) {
      throw new Error("未找到课程表分页器，无法核对学期总数");
    }
    return parsePaginationTotal(paginator.textContent);
  }

  function parsePaginationTotal(value) {
    const text = clean(value).normalize("NFKC");
    const match =
      text.match(/\bof\s*([\d,]+)/i) ||
      text.match(/共\s*([\d,]+)\s*条?/) ||
      text.match(/\/\s*([\d,]+)\s*$/);
    if (!match) {
      throw new Error("无法从课程表分页器解析总记录数，页面结构可能已变化");
    }
    const total = Number.parseInt(match[1].replaceAll(",", ""), 10);
    if (!Number.isSafeInteger(total) || total <= 0) {
      throw new Error("课程表分页总记录数无效");
    }
    return total;
  }

  function parsePaginationWindow(value) {
    const text = clean(value).normalize("NFKC");
    const match = text.match(/([\d,]+)\s*-\s*([\d,]+)\s+of\s+([\d,]+)/i);
    if (!match) throw new Error("无法从课程表分页器解析当前页范围");
    const [start, end, total] = match.slice(1).map((part) =>
      Number.parseInt(part.replaceAll(",", ""), 10)
    );
    if (
      ![start, end, total].every(Number.isSafeInteger) ||
      start < 1 ||
      end < start ||
      total < end
    ) {
      throw new Error("课程表分页范围无效");
    }
    return { start, end, total };
  }

  function paginationHasNext(value) {
    const page = parsePaginationWindow(value);
    return page.end < page.total;
  }

  function cellByHeader(row, headers, names) {
    const cells = Array.from(row.querySelectorAll("td"));
    const matchingIndexes = headers.flatMap((header, index) =>
      names.includes(header) ? [index] : []
    );
    if (matchingIndexes.length > 1) {
      throw new Error(`课程表语义表头重复：${names.join("/")}`);
    }
    const [index] = matchingIndexes;
    return index >= 0 ? clean(cells[index]?.textContent) : "";
  }

  function creditCellValue(row, headers, warnings) {
    const byHeader = cellByHeader(row, headers, ["学分"]);
    if (byHeader) return byHeader;
    const titled = row.querySelector('td[data-title*="学分"], .credit');
    if (clean(titled?.textContent)) return clean(titled.textContent);
    warnings.push("课程表缺少可识别的学分表头，已保持学分为空");
    return "";
  }

  function stableNameSourceCode(name) {
    const normalized = clean(name)
      .normalize("NFKC")
      .toLocaleLowerCase("zh-CN")
      .replace(/[\s\-_·•:：,，.。()（）\[\]【】]+/g, "");
    if (normalized.length <= 59) return `name:${normalized}`;
    let hash = 2166136261;
    for (const character of normalized) {
      hash ^= character.codePointAt(0);
      hash = Math.imul(hash, 16777619);
    }
    return `name:${normalized.slice(0, 49)}:${(hash >>> 0).toString(16)}`;
  }

  function deduplicate(records) {
    const values = new Map();
    for (const record of records) {
      const key = `${record.term}\u0000${record.external_id}`;
      if (values.has(key)) throw new Error("采集结果出现重复教学班键");
      values.set(key, record);
    }
    return Array.from(values.values());
  }

  function assertStillAuthenticated() {
    if (/\/(?:login|sso)(?:\/|$)/i.test(window.location.pathname)) {
      throw new Error("登录已失效，未继续采集");
    }
  }

  function classifyError(error) {
    const message = String(error?.message || "");
    if (/登录|401|403/.test(message)) return "authentication_lost";
    if (/429|风控|验证码/.test(message)) return "risk_control";
    if (/学期下拉框存在重复/.test(message)) return "term_options_duplicate";
    if (/当前学期之前不足三个/.test(message)) return "term_options_insufficient";
    if (/并非连续学期/.test(message)) return "term_options_noncontiguous";
    if (/断点学期|四学期范围/.test(message)) return "term_checkpoint_invalid";
    if (/学期切换超时/.test(message)) return "term_switch_timeout";
    if (/学期下拉框|学期控件|当前已选学期/.test(message)) return "term_control_changed";
    if (/每页数量控件|每页 1000 条/.test(message)) return "page_size_contract_changed";
    if (/分页器|总记录数|完整性校验/.test(message)) return "pagination_contract_changed";
    if (/缺少教学班ID、代码或课程名|未找到全校开课表格|语义表头重复/.test(message)) {
      return "course_table_contract_changed";
    }
    if (/学分表头/.test(message)) return "credit_contract_changed";
    if (/页面|表格|学期|行缺少/.test(message)) return "page_contract_changed";
    return "capture_failed";
  }

  async function waitForTable(context = "课程表") {
    await waitUntil(() => {
      const table = document.querySelector("#table tbody");
      const loading = document.querySelector("#table td.dataTables_empty");
      return table && !loading;
    }, 20000, `等待${context}加载超时`);
  }

  function tableFingerprint() {
    return Array.from(document.querySelectorAll('#table input[name="model_id"]'))
      .slice(0, 3)
      .map((node) => node.value)
      .join("|");
  }

  async function waitUntil(predicate, timeoutMs, timeoutMessage = "等待教务页面加载超时") {
    const started = Date.now();
    while (!predicate()) {
      if (Date.now() - started > timeoutMs) throw new Error(timeoutMessage);
      await wait(250);
    }
  }

  function waitJitter() {
    return wait(MIN_DELAY_MS + Math.floor(Math.random() * (MAX_DELAY_MS - MIN_DELAY_MS + 1)));
  }

  function wait(milliseconds) {
    return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
  }

  function clean(value) {
    return (value || "").replace(/\s+/g, " ").trim();
  }

  function optionalText(value) {
    const text = clean(value);
    return text && text !== "-" ? text : null;
  }

  function parseOptionalNumber(value) {
    if (!value) return null;
    const result = Number.parseFloat(value);
    return Number.isFinite(result) ? result : null;
  }

  function downloadJson(payload, filename) {
    return new Promise((resolve, reject) => {
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      GM_download({
        url,
        name: filename,
        saveAs: false,
        onload: () => {
          URL.revokeObjectURL(url);
          resolve();
        },
        onerror: (error) => {
          URL.revokeObjectURL(url);
          reject(new Error(`JSON 下载失败：${error?.error || "未知错误"}`));
        },
        ontimeout: () => {
          URL.revokeObjectURL(url);
          reject(new Error("JSON 下载超时"));
        },
      });
    });
  }

  function notifyProgress(callbackUrl, nonce, term, count, stage) {
    const url = new URL(callbackUrl);
    url.pathname = "/progress";
    url.search = "";
    url.searchParams.set("nonce", nonce);
    url.searchParams.set("stage", stage);
    url.searchParams.set("count", String(count));
    if (term) url.searchParams.set("term", term);
    return notifyController(url.toString());
  }

  function notifyTermPlan(callbackUrl, nonce, currentTerm, terms, availableCount) {
    const url = new URL(callbackUrl);
    url.pathname = "/term-plan";
    url.search = "";
    url.searchParams.set("nonce", nonce);
    url.searchParams.set("current_term", currentTerm);
    url.searchParams.set("terms", terms.join(","));
    url.searchParams.set("available_count", String(availableCount));
    return notifyController(url.toString());
  }

  function notifyController(url) {
    return new Promise((resolve, reject) => {
      GM_xmlhttpRequest({
        method: "GET",
        url,
        timeout: 10000,
        onload: (response) => {
          if (response.status === 200) resolve();
          else reject(new Error(`本机控制器拒绝回调：${response.status}`));
        },
        onerror: () => reject(new Error("无法通知本机控制器")),
        ontimeout: () => reject(new Error("通知本机控制器超时")),
      });
    });
  }

  function clearTrigger() {
    history.replaceState(null, "", `${location.pathname}${location.search}`);
  }

  function decodeBase64Url(value) {
    const padded = value.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(value.length / 4) * 4, "=");
    const binary = window.atob(padded);
    const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  }
})();
