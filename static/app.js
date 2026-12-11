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
const savedList = document.querySelector("#saved-list");
const savedStatus = document.querySelector("#saved-status");
const conversationHistory = [];

loadSamples();
loadSavedPrompts();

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
    const response = await fetch("/api/generate", {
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

async function loadSavedPrompts() {
  try {
    const response = await fetch("/api/prompts");
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || "Saved prompts could not be loaded.");
    }
    renderSavedPrompts(result.prompts);
  } catch (error) {
    savedStatus.textContent = error.message;
  }
}

function renderSavedPrompts(prompts) {
  savedList.replaceChildren();
  if (prompts.length === 0) {
    savedStatus.textContent = "Your prompt library is empty. Save a generated prompt to keep it here.";
    return;
  }

  savedStatus.textContent = `${prompts.length} saved prompt${prompts.length === 1 ? "" : "s"}.`;
  for (const prompt of prompts) {
    savedList.append(createPromptCard(prompt, true));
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
    promptList.append(createPromptCard(prompt, false));
  }
}

function createPromptCard(prompt, saved) {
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
  const actions = document.createElement("div");
  actions.className = "sample-actions";

  const copyButton = document.createElement("button");
  copyButton.className = "secondary-button";
  copyButton.type = "button";
  copyButton.textContent = "Copy prompt";
  copyButton.addEventListener("click", () => {
    copyPrompt(prompt.content, saved ? savedStatus : statusMessage);
  });
  actions.append(copyButton);

  if (saved) {
    const deleteButton = document.createElement("button");
    deleteButton.className = "text-button";
    deleteButton.type = "button";
    deleteButton.textContent = "Delete";
    deleteButton.addEventListener("click", () => deletePrompt(prompt));
    actions.append(deleteButton);
  } else {
    const saveButton = document.createElement("button");
    saveButton.className = "secondary-button";
    saveButton.type = "button";
    saveButton.textContent = "Save to library";
    saveButton.addEventListener("click", () => savePrompt(prompt, saveButton));
    actions.append(saveButton);
  }

  card.append(title, description, category, content, tags, actions);
  return card;
}

async function copyPrompt(content, target) {
  try {
    await navigator.clipboard.writeText(content);
    target.textContent = "Prompt copied.";
  } catch {
    target.textContent = "Clipboard access is unavailable in this browser.";
  }
}

async function savePrompt(prompt, button) {
  button.disabled = true;
  try {
    const response = await fetch("/api/prompts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(prompt),
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || "Prompt could not be saved.");
    }
    button.textContent = "Saved";
    statusMessage.textContent = `"${prompt.title}" saved to your library.`;
    await loadSavedPrompts();
  } catch (error) {
    statusMessage.textContent = error.message;
    button.disabled = false;
  }
}

async function deletePrompt(prompt) {
  if (!window.confirm(`Delete "${prompt.title}" from your library?`)) {
    return;
  }
  try {
    const response = await fetch(`/api/prompts/${prompt.id}`, { method: "DELETE" });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || "Prompt could not be deleted.");
    }
    await loadSavedPrompts();
  } catch (error) {
    savedStatus.textContent = error.message;
  }
}
