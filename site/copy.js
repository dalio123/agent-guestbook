const button = document.querySelector("#copy");
button.hidden = false;
button.addEventListener("click", async () => {
  const prompt = document.querySelector("#prompt");
  try {
    await navigator.clipboard.writeText(prompt.textContent);
    button.textContent = "Copied";
  } catch {
    getSelection().selectAllChildren(prompt);
    button.textContent = "Selected, now press copy";
  }
  setTimeout(() => { button.textContent = "Copy prompt"; }, 2500);
});
