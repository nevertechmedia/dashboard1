const form = document.querySelector("#prompt-form");
const input = document.querySelector("#message");
const submitButton = document.querySelector("#submit-button");
const statusMessage = document.querySelector("#status");
const charCount = document.querySelector("#char-count");
const results = document.querySelector("#results");
const responseMessage = document.querySelector("#response-message");
const questions = document.querySelector("#questions");
const promptList = document.querySelector("#prompt-list");
const sampleList = document.querySelector("#sample-list");
const sampleStatus = document.querySelector("#sample-status");
const conversationHistory = [];

loadSamples();

input.addEventListener("input", () => {
  charCount.textContent = `${input.value.length.toLocaleString()} / 8,000`;
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) {
    statusMessage.textContent = "Enter an idea or request.";
    return;
  }

  submitButton.disabled = true;
  statusMessage.textContent = "Generating prompts…";

  try {
    const response = await fetch("/api/prompts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, history: conversationHistory }),
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || "Copilot could not complete the request.");
    }

    conversationHistory.push(
      { role: "user", content: message },
      { role: "assistant", content: JSON.stringify(result) },
    );
    if (conversationHistory.length > 6) {
      conversationHistory.splice(0, conversationHistory.length - 6);
    }
    input.value = "";
    charCount.textContent = "0 / 8,000";
    renderResult(result);
    statusMessage.textContent = "";
  } catch (error) {
    statusMessage.textContent = error.message;
  } finally {
    submitButton.disabled = false;
  }
});

document.querySelector("#new-session").addEventListener("click", () => {
  conversationHistory.length = 0;
  input.value = "";
  charCount.textContent = "0 / 8,000";
  results.hidden = true;
  statusMessage.textContent = "";
  input.focus();
});

async function loadSamples() {
  try {
    const response = await fetch("/static/sample_prompts.json");
    if (!response.ok) {
      throw new Error("Sample prompts could not be loaded.");
    }
    renderSamples(await response.json());
  } catch (error) {
    sampleStatus.textContent = error.message;
  }
}

function renderSamples(samples) {
  for (const sample of samples) {
    const card = document.createElement("article");
    card.className = "sample-card";
    const category = document.createElement("p");
    category.className = "category";
    category.textContent = sample.category;
    const title = document.createElement("h3");
    title.textContent = sample.title;
    const description = document.createElement("p");
    description.className = "prompt-description";
    description.textContent = sample.description;
    const actions = document.createElement("div");
    actions.className = "sample-actions";

    const useButton = document.createElement("button");
    useButton.className = "secondary-button";
    useButton.type = "button";
    useButton.textContent = "Use as a starting point";
    useButton.addEventListener("click", () => {
      conversationHistory.length = 0;
      input.value = `Refine this sample prompt for my needs:\n\n${sample.content}`;
      charCount.textContent = `${input.value.length.toLocaleString()} / 8,000`;
      results.hidden = true;
      statusMessage.textContent = "";
      input.focus();
      input.scrollIntoView({ behavior: "smooth", block: "center" });
    });

    const copyButton = document.createElement("button");
    copyButton.className = "text-button";
    copyButton.type = "button";
    copyButton.textContent = "Copy";
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(sample.content);
        sampleStatus.textContent = `"${sample.title}" copied.`;
      } catch {
        sampleStatus.textContent = "Clipboard access is unavailable in this browser.";
      }
    });

    actions.append(useButton, copyButton);
    card.append(category, title, description, actions);
    sampleList.append(card);
  }
}

function renderResult(result) {
  results.hidden = false;
  responseMessage.textContent = result.message;
  questions.replaceChildren();
  promptList.replaceChildren();
  questions.hidden = result.status !== "needs_input";

  if (result.status === "needs_input") {
    const heading = document.createElement("h3");
    heading.textContent = "A few details would help";
    const list = document.createElement("ul");
    for (const question of result.questions) {
      const item = document.createElement("li");
      item.textContent = question;
      list.append(item);
    }
    questions.append(heading, list);
    input.focus();
    return;
  }

  for (const prompt of result.prompts) {
    const card = document.createElement("article");
    card.className = "prompt-card";

    const title = document.createElement("h3");
    title.textContent = prompt.title;
    const description = document.createElement("p");
    description.className = "prompt-description";
    description.textContent = prompt.description;
    const category = document.createElement("p");
    category.className = "category";
    category.textContent = prompt.category;
    const content = document.createElement("pre");
    content.className = "prompt-content";
    content.textContent = prompt.content;
    const tags = document.createElement("p");
    tags.className = "tags";
    tags.textContent = prompt.tags.map((tag) => `#${tag}`).join(" ");
    const copyButton = document.createElement("button");
    copyButton.className = "secondary-button";
    copyButton.type = "button";
    copyButton.textContent = "Copy prompt";
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(prompt.content);
        statusMessage.textContent = "Prompt copied.";
      } catch {
        statusMessage.textContent = "Clipboard access is unavailable in this browser.";
      }
    });

    card.append(title, description, category, content, tags, copyButton);
    promptList.append(card);
  }
}
