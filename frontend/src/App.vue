<template>
  <div class="chat-page">
    <div class="page-bg" aria-hidden="true"></div>

    <header class="page-header">
      <div class="brand">
        <div class="brand-mark">
          <img src="/assistant-avatar.png" alt="安安" class="brand-avatar" />
        </div>
        <div>
          <h1 class="title">金融智能问数</h1>
          <p class="subtitle">自然语言数据查询 · 经营分析助手</p>
        </div>
      </div>
      <div class="header-actions">
        <button type="button" class="btn-new-chat" :disabled="loading" @click="startNewChat">
          新对话
        </button>
        <div class="header-status">
          <span class="status-dot"></span>
          <span class="status-text">在线</span>
        </div>
      </div>
    </header>

    <div ref="messagesEl" class="messages">
      <div class="messages-inner">
        <div
          v-for="(msg, index) in messages"
          :key="index"
          :class="['message-row', msg.role]"
        >
          <div v-if="msg.role === 'assistant'" class="avatar assistant-avatar">
            <img src="/assistant-avatar.png" alt="安安" class="avatar-img" />
          </div>

          <div
            class="bubble"
            :class="{
              'welcome-bubble': msg.type === 'welcome',
              'answer-bubble': msg.type === 'answer',
            }"
          >
            <div v-if="msg.type === 'welcome'" class="welcome">
              <p class="welcome-text">{{ msg.content }}</p>
              <p class="chips-hint">您可以这样问</p>
              <div class="welcome-chips">
                <button
                  v-for="item in msg.examples"
                  :key="item"
                  type="button"
                  class="chip"
                  :disabled="loading"
                  @click="useExample(item)"
                >
                  {{ item }}
                </button>
              </div>
            </div>

            <div v-else-if="msg.type === 'text'">{{ msg.content }}</div>

            <div v-else-if="msg.type === 'answer'" class="answer-card">
              <button
                type="button"
                class="steps-toggle"
                :disabled="!msg.done"
                @click="toggleAnswerCollapse(msg)"
              >
                <span class="steps-title-inline">
                  {{ msg.done && msg.collapsed ? "分析完成" : "分析进度" }}
                </span>
                <span v-if="msg.done && msg.collapsed" class="steps-done-mark">✓</span>
                <span v-if="msg.done" class="chevron" :class="{ open: !msg.collapsed }">›</span>
              </button>

              <div v-show="!msg.collapsed || !msg.done" class="phases">
                <div v-for="phase in msg.phases" :key="phase.id" class="phase">
                  <span class="dot" :class="phase.status"></span>
                  <span>{{ phase.label }}</span>
                </div>
              </div>

              <div v-if="msg.sql" class="sql-block">
                <div class="sql-meta">
                  <span class="sql-label">查询语句</span>
                  <button type="button" class="btn-copy" @click="copySql(msg.sql)">复制</button>
                </div>
                <pre class="sql-code">{{ msg.sql }}</pre>
              </div>

              <div v-if="msg.metric" class="metric-card">
                <div class="table-caption">查询结果</div>
                <div class="metric-label">{{ msg.metric.label }}</div>
                <div class="metric-value">{{ msg.metric.value }}</div>
              </div>

              <div v-else-if="msg.table" class="table-wrap">
                <div class="table-caption">查询结果</div>
                <p v-if="msg.resultTruncated" class="result-hint">
                  共 {{ msg.resultTotalRows }} 条，当前展示前 {{ msg.table.rows.length }} 条
                </p>
                <table class="result-table">
                  <thead>
                    <tr>
                      <th v-for="col in msg.table.columns" :key="col">{{ col }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(row, rIdx) in msg.table.rows" :key="rIdx">
                      <td v-for="col in msg.table.columns" :key="col">
                        {{ formatValue(col, row[col]) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div v-else-if="msg.resultEmpty" class="empty-result">
                <div class="table-caption">查询结果</div>
                <p>未查询到符合条件的数据</p>
              </div>

              <div v-if="msg.error" class="error-text">{{ msg.error }}</div>
            </div>

            <div v-else-if="msg.type === 'error'" class="error-text">
              {{ msg.content }}
            </div>
          </div>

          <div v-if="msg.role === 'user'" class="avatar user-avatar">
            <img src="/user-avatar.jpeg" alt="用户" class="avatar-img" />
          </div>
        </div>
      </div>
      <div class="messages-bottom-spacer"></div>
    </div>

    <div class="input-wrapper">
      <div class="input-panel">
        <div class="quick-chips-bar">
          <span class="quick-label">常用问题</span>
          <div class="quick-chips-wrap">
            <button
              v-for="item in exampleQuestions"
              :key="item"
              type="button"
              class="chip chip-compact"
              :disabled="loading"
              @click="useExample(item)"
            >
              {{ item }}
            </button>
          </div>
        </div>
        <div class="input-box">
          <input
            v-model="question"
            placeholder="请输入分析需求，如：本月放款额是多少"
            :disabled="loading"
            @keyup.enter="sendQuestion"
          />
          <button
            type="button"
            class="btn-query"
            :class="{ 'is-loading': loading }"
            :disabled="loading || !question.trim()"
            @click="sendQuestion"
          >
            <span v-if="loading" class="btn-spinner" aria-hidden="true"></span>
            {{ loading ? "分析中…" : "查询" }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { nextTick, ref } from "vue";

const API_URL = "/api/query";

const exampleQuestions = [
  "本月放款额是多少",
  "当前贷款余额是多少",
  "本月新增客户数是多少",
  "各渠道新增客户数对比",
  "哪个贷款产品申请最多",
];

const PHASE_ORDER = ["understand", "generate", "execute", "result"];

const STAGE_TO_PHASE = {
  提取关键字: "understand",
  召回指标信息: "understand",
  召回字段信息: "understand",
  召回字段取值: "understand",
  过滤表信息: "understand",
  过滤指标信息: "understand",
  合并召回信息: "understand",
  添加额外上下文: "understand",
  生成sql语句: "generate",
  校验sql语句: "generate",
  校正sql语句: "generate",
  执行sql语句: "execute",
};

const MONEY_KEYWORDS = /金额|余额|放款|收入|支出|利润|资产|负债|授信|额度|交易|成本|费用/;
const COUNT_KEYWORDS = /数|量|笔|户|次|个|件|条|人/;

function createWelcomeMessage() {
  return {
    role: "assistant",
    type: "welcome",
    content:
      "您好，我是智能问数助手安安，可协助查询放款、余额、客户、渠道及风控相关指标。您可选用下方快捷问题，或在输入框描述分析需求。",
    examples: exampleQuestions,
  };
}

function createPhases() {
  return [
    { id: "understand", label: "理解问题", status: "pending" },
    { id: "generate", label: "生成查询", status: "pending" },
    { id: "execute", label: "执行查询", status: "pending" },
    { id: "result", label: "返回结果", status: "pending" },
  ];
}

function createAnswerMessage() {
  return {
    role: "assistant",
    type: "answer",
    phases: createPhases(),
    collapsed: false,
    done: false,
    sql: null,
    metric: null,
    table: null,
    resultEmpty: false,
    resultTruncated: false,
    resultTotalRows: 0,
    error: null,
  };
}

const question = ref("");
const loading = ref(false);
const messages = ref([createWelcomeMessage()]);
const messagesEl = ref(null);

function scrollToBottom() {
  const el = messagesEl.value;
  if (!el) return;
  el.scrollTop = el.scrollHeight;
}

function useExample(text) {
  if (loading.value) return;
  question.value = text;
  sendQuestion();
}

function startNewChat() {
  if (loading.value) return;
  messages.value = [createWelcomeMessage()];
  question.value = "";
}

function toggleAnswerCollapse(msg) {
  if (!msg.done) return;
  msg.collapsed = !msg.collapsed;
}

function updatePhases(answer, stage) {
  const phaseId = STAGE_TO_PHASE[stage];
  if (!phaseId) return;
  const idx = PHASE_ORDER.indexOf(phaseId);
  answer.phases.forEach((p, i) => {
    if (i < idx) p.status = "success";
    else if (i === idx) p.status = "running";
    else if (p.status !== "success") p.status = "pending";
  });
}

function markPhasesSuccess(answer) {
  answer.phases.forEach((p) => {
    p.status = "success";
  });
}

function formatValue(col, val) {
  if (val === null || val === undefined || val === "") return "—";
  const n = Number(val);
  if (Number.isNaN(n) || String(val).trim() === "") return val;
  if (MONEY_KEYWORDS.test(col)) {
    return `¥${n.toLocaleString("zh-CN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }
  if (COUNT_KEYWORDS.test(col) && Number.isInteger(n)) {
    return n.toLocaleString("zh-CN");
  }
  if (Number.isInteger(n)) {
    return n.toLocaleString("zh-CN");
  }
  return n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function buildResultPayload(rows) {
  if (!rows.length) {
    return { metric: null, table: null };
  }
  const columns = Object.keys(rows[0]);
  if (rows.length === 1 && columns.length === 1) {
    const col = columns[0];
    return {
      metric: { label: col, value: formatValue(col, rows[0][col]) },
      table: null,
    };
  }
  return {
    metric: null,
    table: { columns, rows },
  };
}

async function copySql(sql) {
  try {
    await navigator.clipboard.writeText(sql);
  } catch {
    /* clipboard unavailable */
  }
}

async function sendQuestion() {
  const q = question.value.trim();
  if (!q || loading.value) return;

  question.value = "";
  loading.value = true;

  messages.value.push({ role: "user", type: "text", content: q });

  const answerIndex = messages.value.push(createAnswerMessage()) - 1;
  const answer = () => messages.value[answerIndex];

  await nextTick();
  scrollToBottom();

  try {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q }),
    });

    if (!response.ok) {
      const text = await response.text();
      throw new Error(`HTTP ${response.status}: ${text.slice(0, 200)}`);
    }

    if (!response.body) throw new Error("服务器未返回流");

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() || "";

      for (const evt of events) {
        const line = evt.trim();
        if (!line.startsWith("data:")) continue;

        let data;
        try {
          data = JSON.parse(line.replace(/^data:\s*/, ""));
        } catch {
          continue;
        }

        const msg = answer();

        if (data.stage) {
          updatePhases(msg, data.stage);
          if (data.sql) msg.sql = data.sql;
        }

        if (data.sql && !data.stage) {
          msg.sql = data.sql;
        }

        if (data.error) {
          msg.error = data.error;
          const running = msg.phases.find((p) => p.status === "running");
          if (running) running.status = "error";
        }

        if (Array.isArray(data.result)) {
          markPhasesSuccess(msg);
          msg.resultTruncated = Boolean(data.result_truncated);
          msg.resultTotalRows = data.result_total_rows ?? data.result.length;

          if (data.result.length === 0) {
            msg.resultEmpty = true;
            msg.metric = null;
            msg.table = null;
          } else {
            msg.resultEmpty = false;
            const { metric, table } = buildResultPayload(data.result);
            msg.metric = metric;
            msg.table = table;
          }
        }

        await nextTick();
        scrollToBottom();
      }
    }

    const msg = answer();
    markPhasesSuccess(msg);
    msg.done = true;
    msg.collapsed = true;
  } catch (e) {
    const msg = answer();
    msg.error = e?.message || "请求失败";
    const running = msg.phases.find((p) => p.status === "running");
    if (running) running.status = "error";
    else if (msg.phases[0]) msg.phases[0].status = "error";
    msg.done = true;
    msg.collapsed = false;
  } finally {
    loading.value = false;
    await nextTick();
    scrollToBottom();
  }
}
</script>

<style scoped>
:global(html),
:global(body) {
  height: 100%;
  margin: 0;
}
:global(body) {
  display: block !important;
  place-items: unset !important;
  font-family: "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
:global(#app) {
  height: 100%;
  max-width: none !important;
  margin: 0 !important;
  padding: 0 !important;
}

.chat-page {
  position: relative;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #eef2f7;
}

.page-bg {
  position: absolute;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background-image: url("/page-bg.jpg");
  background-repeat: no-repeat;
  background-position: center center;
  background-size: cover;
}

.page-bg::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(
    180deg,
    rgba(247, 249, 252, 0.8) 0%,
    rgba(238, 242, 247, 0.88) 50%,
    rgba(244, 246, 249, 0.84) 100%
  );
}

.page-header {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 28px;
  background: linear-gradient(135deg, #0b2545 0%, #153d63 55%, #1a4d72 100%);
  border-bottom: 2px solid #c9a227;
  box-shadow: 0 2px 12px rgba(11, 37, 69, 0.25);
}

.brand {
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-mark {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  overflow: hidden;
  border: 2px solid rgba(201, 162, 39, 0.7);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
  flex-shrink: 0;
}

.brand-avatar {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.title {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  color: #fff;
  letter-spacing: 0.06em;
}

.subtitle {
  margin: 3px 0 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.72);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.btn-new-chat {
  padding: 6px 14px;
  font-size: 12px;
  color: #fff;
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
}

.btn-new-chat:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.22);
}

.btn-new-chat:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.header-status {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.15);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #4cd964;
  box-shadow: 0 0 6px rgba(76, 217, 100, 0.8);
}

.status-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.85);
}

.messages {
  position: relative;
  z-index: 1;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 16px 210px;
}

.messages-inner {
  max-width: 900px;
  margin: 0 auto;
  padding: 16px 20px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.42);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.65);
}

.message-row {
  display: flex;
  margin-bottom: 18px;
}
.message-row.assistant {
  justify-content: flex-start;
}
.message-row.user {
  justify-content: flex-end;
}

.avatar {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 12px;
  flex-shrink: 0;
}

.assistant-avatar {
  padding: 0;
  overflow: hidden;
  border: 2px solid rgba(201, 162, 39, 0.55);
  background: #fff;
}

.avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.user-avatar {
  padding: 0;
  overflow: hidden;
  border: 2px solid rgba(21, 61, 99, 0.25);
  background: #eef2f7;
}

.bubble {
  max-width: min(780px, 78%);
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.98);
  border: 1px solid #e4e9f0;
  box-shadow: 0 2px 12px rgba(11, 37, 69, 0.1);
}

.welcome-bubble,
.answer-bubble {
  border-left: 3px solid #c9a227;
}

.message-row.user .bubble {
  background: linear-gradient(135deg, #0b2545, #153d63);
  border-color: #0b2545;
  color: #fff;
}

.welcome-text {
  margin: 0 0 10px;
  font-size: 14px;
  line-height: 1.7;
  color: #2c3e50;
}

.chips-hint {
  margin: 0 0 10px;
  font-size: 12px;
  font-weight: 600;
  color: #153d63;
}

.welcome-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 7px 14px;
  font-size: 12px;
  border: 1px solid #d4dce8;
  border-radius: 6px;
  background: #f5f8fc;
  color: #153d63;
  cursor: pointer;
  transition: all 0.18s ease;
  white-space: nowrap;
}

.chip-compact {
  padding: 5px 12px;
  flex-shrink: 0;
}

.chip:hover:not(:disabled) {
  background: #0b2545;
  border-color: #0b2545;
  color: #fff;
}

.chip:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.answer-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.steps-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 0;
  border: none;
  background: none;
  cursor: default;
  text-align: left;
}

.steps-toggle:not(:disabled) {
  cursor: pointer;
}

.steps-title-inline {
  font-size: 12px;
  font-weight: 600;
  color: #153d63;
}

.steps-done-mark {
  color: #2e9d6a;
  font-weight: 700;
}

.chevron {
  margin-left: auto;
  font-size: 16px;
  color: #7a8fa3;
  transform: rotate(90deg);
  transition: transform 0.2s;
}

.chevron.open {
  transform: rotate(-90deg);
}

.phases {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-bottom: 4px;
  border-bottom: 1px solid #eef2f7;
}

.phase {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #3d4f63;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.dot.pending {
  background: #d0d7e2;
}

.dot.running {
  background: #c9a227;
  animation: pulse 1.2s ease-in-out infinite;
}

.dot.success {
  background: #2e9d6a;
}

.dot.error {
  background: #c0392b;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.4;
  }
}

.sql-block {
  max-width: 100%;
}

.sql-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.sql-label,
.table-caption {
  font-size: 12px;
  font-weight: 600;
  color: #153d63;
}

.btn-copy {
  padding: 3px 10px;
  font-size: 11px;
  color: #153d63;
  background: #f5f8fc;
  border: 1px solid #d4dce8;
  border-radius: 4px;
  cursor: pointer;
}

.btn-copy:hover {
  background: #eef4fa;
}

.sql-code {
  margin: 0;
  padding: 12px 14px;
  font-size: 12px;
  line-height: 1.55;
  font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
  background: #0f2035;
  color: #c8d6e5;
  border-radius: 8px;
  border-left: 3px solid #c9a227;
  overflow-x: auto;
  white-space: pre;
}

.metric-card {
  padding: 16px 20px;
  border-radius: 10px;
  background: linear-gradient(135deg, #f5f8fc 0%, #fff 100%);
  border: 1px solid #e4e9f0;
}

.metric-label {
  font-size: 13px;
  color: #5a6d82;
  margin-bottom: 8px;
}

.metric-value {
  font-size: 28px;
  font-weight: 600;
  color: #0b2545;
  letter-spacing: 0.02em;
}

.table-wrap {
  max-width: 100%;
  overflow-x: auto;
}

.result-table {
  width: max-content;
  min-width: 100%;
  border-collapse: collapse;
  border-radius: 6px;
  overflow: hidden;
}

.result-table th,
.result-table td {
  border: 1px solid #e4e9f0;
  padding: 8px 14px;
  white-space: nowrap;
  font-size: 13px;
  text-align: left;
}

.result-table th {
  background: linear-gradient(180deg, #0b2545, #153d63);
  color: #fff;
  font-weight: 500;
}

.result-table tbody tr:nth-child(even) {
  background: #f8fafc;
}

.result-table tbody tr:hover {
  background: #eef4fa;
}

.error-text {
  color: #c0392b;
  font-weight: 500;
  font-size: 13px;
}

.empty-result p {
  margin: 0;
  font-size: 13px;
  color: #5a6d82;
}

.result-hint {
  margin: 0 0 10px;
  font-size: 12px;
  color: #5a6d82;
}

.input-wrapper {
  position: fixed;
  z-index: 2;
  left: 0;
  right: 0;
  bottom: 16px;
  display: flex;
  justify-content: center;
  padding: 0 16px;
  pointer-events: none;
}

.input-panel {
  pointer-events: auto;
  width: 100%;
  max-width: 900px;
}

.quick-chips-bar {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 8px;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.94);
  border: 1px solid #e4e9f0;
  box-shadow: 0 4px 16px rgba(11, 37, 69, 0.08);
}

.quick-label {
  font-size: 12px;
  font-weight: 600;
  color: #153d63;
  flex-shrink: 0;
  line-height: 28px;
}

.quick-chips-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.input-box {
  display: flex;
  gap: 10px;
  padding: 6px 6px 6px 20px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.98);
  border: 1px solid #d4dce8;
  box-shadow: 0 8px 28px rgba(11, 37, 69, 0.12);
}

.input-box input {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  color: #2c3e50;
  min-width: 0;
}

.input-box input::placeholder {
  color: #9aa8b8;
}

.btn-query {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 10px 22px;
  border-radius: 8px;
  border: none;
  background: linear-gradient(135deg, #0b2545, #1a4d72);
  color: #fff;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.04em;
  transition: opacity 0.15s;
  flex-shrink: 0;
}

.btn-query:hover:not(:disabled) {
  background: linear-gradient(135deg, #153d63, #1f5a85);
}

.btn-query:disabled:not(.is-loading) {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-query.is-loading {
  opacity: 1;
  cursor: wait;
}

.btn-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.35);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.messages-bottom-spacer {
  height: 200px;
}

@media (max-width: 768px) {
  .messages {
    padding: 12px 8px 200px;
  }
  .messages-inner {
    padding: 12px;
  }
  .bubble {
    max-width: 88%;
  }
  .page-header {
    padding: 12px 16px;
  }
  .quick-chips-bar {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
