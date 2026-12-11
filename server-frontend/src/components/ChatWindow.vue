<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";

import { api } from "../api";
import "../styles/chat.css";

const configExample = `{
  "baseUrl": "https://api.openai.com/v1",
  "apiKey": "your-key",
  "model": "gpt-4o-mini"
}`;

const open = ref(false);
const configured = ref(false);
const model = ref("");
const configPath = ref("");
const configError = ref("");
const statusError = ref("");
const loadingStatus = ref(false);
const copied = ref(false);
const draft = ref("");
const sending = ref(false);
const messages = ref([]);
const listRef = ref(null);
const inputRef = ref(null);

const canSend = computed(() => (
  configured.value
  && !sending.value
  && !loadingStatus.value
  && draft.value.trim().length > 0
));

const subtitle = computed(() => {
  if (loadingStatus.value) {
    return "Checking configuration";
  }
  if (configured.value) {
    return model.value || "Ready";
  }
  return "Not configured";
});

function transcript() {
  return messages.value
    .filter((item) => !item.local)
    .map(({ role, content }) => ({ role, content }));
}

async function refreshStatus() {
  loadingStatus.value = true;
  statusError.value = "";
  try {
    const status = await api.getChatStatus();
    configured.value = Boolean(status.configured);
    model.value = status.model || "";
    configPath.value = status.configPath || "";
    configError.value = status.error || "";
  } catch (error) {
    configured.value = false;
    statusError.value = error?.message || "Could not reach chat";
  } finally {
    loadingStatus.value = false;
  }
}

async function toggle() {
  open.value = !open.value;
  if (!open.value) {
    return;
  }
  await refreshStatus();
  await nextTick();
  if (configured.value) {
    inputRef.value?.focus();
  }
}

function close() {
  open.value = false;
}

async function copyPath() {
  if (!configPath.value) {
    return;
  }
  try {
    await navigator.clipboard.writeText(configPath.value);
    copied.value = true;
    window.setTimeout(() => {
      copied.value = false;
    }, 1500);
  } catch {
    copied.value = false;
  }
}

async function scrollToEnd() {
  await nextTick();
  const list = listRef.value;
  if (list) {
    list.scrollTop = list.scrollHeight;
  }
}

async function send() {
  const text = draft.value.trim();
  if (!text || !canSend.value) {
    return;
  }
  const history = [...transcript(), { role: "user", content: text }];
  messages.value = [...messages.value, { role: "user", content: text }];
  draft.value = "";
  sending.value = true;
  await scrollToEnd();
  try {
    const result = await api.sendChat(history);
    messages.value = [...messages.value, { role: "assistant", content: result.reply || "" }];
  } catch (error) {
    messages.value = [
      ...messages.value,
      {
        role: "assistant",
        content: error?.message || "Chat failed",
        local: true,
      },
    ];
  } finally {
    sending.value = false;
    await scrollToEnd();
    inputRef.value?.focus();
  }
}

function onComposerKeydown(event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    send();
  }
}

function onEscape(event) {
  if (event.key === "Escape" && open.value) {
    close();
  }
}

onMounted(() => window.addEventListener("keydown", onEscape));
onUnmounted(() => window.removeEventListener("keydown", onEscape));
</script>

<template>
  <div class="chat-dock">
    <section
      v-if="open"
      id="app-chat-panel"
      class="chat-panel"
      role="dialog"
      aria-modal="false"
      aria-labelledby="app-chat-title"
    >
      <header class="chat-panel-header">
        <div class="chat-panel-title">
          <strong id="app-chat-title">Ask</strong>
          <span>{{ subtitle }}</span>
        </div>
        <button type="button" class="chat-close" aria-label="Close chat" @click="close">
          ×
        </button>
      </header>

      <div ref="listRef" class="chat-messages" aria-live="polite">
        <div v-if="loadingStatus && !messages.length" class="chat-bubble chat-bubble--assistant chat-bubble--pending">
          Checking chat configuration…
        </div>

        <div v-else-if="statusError" class="chat-setup">
          <p>{{ statusError }}</p>
          <div class="chat-setup-actions">
            <button type="button" class="btn btn-secondary" @click="refreshStatus">Check again</button>
          </div>
        </div>

        <div v-else-if="!configured" class="chat-setup">
          <h2>{{ configError ? "Chat configuration needs attention" : "Chat is not configured" }}</h2>
          <p v-if="configError">{{ configError }}</p>
          <p>
            Add <code>chat.json</code> in the app data folder. That file is app config:
            it stays out of git, and it is not a setting in the app.
          </p>
          <p v-if="configPath" class="chat-config-path">{{ configPath }}</p>
          <pre class="chat-config-example">{{ configExample }}</pre>
          <div class="chat-setup-actions">
            <button v-if="configPath" type="button" class="btn btn-secondary" @click="copyPath">
              {{ copied ? "Copied" : "Copy path" }}
            </button>
            <button type="button" class="btn btn-secondary" @click="refreshStatus">Check again</button>
          </div>
        </div>

        <template v-else>
          <p v-if="!messages.length && !sending" class="chat-bubble chat-bubble--assistant chat-bubble--pending">
            Ask about a card, a deck, storage, prices, or how to use the app.
          </p>
          <article
            v-for="(item, index) in messages"
            :key="index"
            class="chat-bubble"
            :class="[
              item.role === 'user' ? 'chat-bubble--user' : 'chat-bubble--assistant',
              item.local ? 'chat-bubble--error' : '',
            ]"
          >
            {{ item.content }}
          </article>
          <p v-if="sending" class="chat-bubble chat-bubble--assistant chat-bubble--pending">
            Looking that up…
          </p>
        </template>
      </div>

      <form class="chat-compose" @submit.prevent="send">
        <textarea
          ref="inputRef"
          v-model="draft"
          rows="2"
          :disabled="!configured || sending"
          :placeholder="configured ? 'Ask about a card or your collection' : 'Configure chat.json to ask questions'"
          autocomplete="off"
          @keydown="onComposerKeydown"
        />
        <button type="submit" class="btn btn-primary" :disabled="!canSend">
          Send
        </button>
      </form>
    </section>

    <button
      v-if="!open"
      type="button"
      class="chat-launcher"
      aria-expanded="false"
      aria-controls="app-chat-panel"
      @click="toggle"
    >
      Ask
    </button>
  </div>
</template>
