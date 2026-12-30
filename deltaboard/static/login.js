const form = document.getElementById("form");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  const show = (text) => (document.getElementById("error").textContent = text);
  button.disabled = true;
  show("");
  try {
    const res = await fetch("login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: document.getElementById("password").value }),
    });
    if (res.ok) return location.replace("./");
    show(res.status === 429 ? t("login.blocked") : t("login.wrong"));
  } catch {
    show(t("connection_lost"));
  }
  button.disabled = false;
});

loadLanguage(preferredLanguage());
