// Stock search: clicking a result fills the Stock box and shows the listing's currency.
document.addEventListener("click", (event) => {
  const result = event.target.closest(".search-results .result");
  if (!result) return;
  const input = document.getElementById("symbol");
  input.value = result.dataset.symbol;
  document.getElementById("chosen").textContent = result.dataset.label;
  const currency = document.getElementById("price-currency");
  if (currency) currency.textContent = `(in ${result.dataset.currency})`;
  document.getElementById("search-results").innerHTML = "";
  document.getElementById("shares")?.focus();
});

// Escape closes the result list.
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    const list = document.getElementById("search-results");
    if (list) list.innerHTML = "";
  }
});
