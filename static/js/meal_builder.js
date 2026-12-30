/*
 * Meal builder: search foods (English or Bengali), add several to one meal,
 * pick servings or grams, see live totals, then save.
 *
 * The totals shown here are only a preview. The server recalculates everything
 * from the food database when the meal is saved (see core/meals.py).
 * All text from the server is inserted with textContent, never as HTML.
 */
(function () {
  "use strict";

  var root = document.getElementById("builder");
  if (!root) { return; }

  var searchUrl = root.dataset.searchUrl;
  var saveUrl = root.dataset.saveUrl;
  var csrf = root.dataset.csrf;

  var qInput = document.getElementById("food-q");
  var resultsEl = document.getElementById("results");
  var countEl = document.getElementById("search-count");
  var itemsEl = document.getElementById("items");
  var emptyEl = document.getElementById("items-empty");
  var itemCountEl = document.getElementById("item-count");
  var saveBtn = document.getElementById("save-btn");
  var errorEl = document.getElementById("save-error");

  var items = [];            // {food, qty, unit, summaryEl}
  var timer = null;
  var controller = null;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = text; }
    return node;
  }

  function fmt(n, digits) {
    var d = digits === undefined ? 1 : digits;
    return (Math.round(n * Math.pow(10, d)) / Math.pow(10, d)).toString();
  }

  /* ---------------- search ---------------- */
  function macroLine(f) {
    return fmt(f.calories, 0) + " kcal · P " + fmt(f.protein) + "g · C " + fmt(f.carbs) +
           "g · F " + fmt(f.fat) + "g per 100 g";
  }

  function renderResults(data) {
    resultsEl.textContent = "";
    if (!data.results.length) {
      resultsEl.appendChild(el("div", "empty", "No foods found. Try another spelling or fewer words."));
      countEl.textContent = "";
      return;
    }
    data.results.forEach(function (f) {
      var row = el("button", "result");
      row.type = "button";
      var text = el("span", "result-text");
      var title = el("span", "result-name", f.name);
      if (f.bangladeshi) { title.appendChild(el("span", "tag", "BD")); }
      text.appendChild(title);
      if (f.name_bn) { text.appendChild(el("span", "result-bn", f.name_bn)); }
      text.appendChild(el("span", "result-macros", macroLine(f)));
      row.appendChild(text);
      row.appendChild(el("span", "add", "+"));
      row.setAttribute("aria-label", "Add " + f.name);
      row.addEventListener("click", function () { addFood(f); });
      resultsEl.appendChild(row);
    });
    countEl.textContent = data.count > data.shown
      ? data.count + " foods found, showing the first " + data.shown + ". Add more words to narrow it down."
      : data.count + " food" + (data.count === 1 ? "" : "s") + " found.";
  }

  function search() {
    var q = qInput.value.trim();
    if (controller) { controller.abort(); }
    if (!q) {
      resultsEl.textContent = "";
      countEl.textContent = "";
      return;
    }
    controller = new AbortController();
    fetch(searchUrl + "?q=" + encodeURIComponent(q), {
      credentials: "same-origin",
      signal: controller.signal,
      headers: { "Accept": "application/json" }
    }).then(function (r) {
      var type = r.headers.get("content-type") || "";
      if (!r.ok || type.indexOf("json") === -1) { throw new Error("search failed"); }
      return r.json();
    }).then(renderResults).catch(function (e) {
      if (e.name === "AbortError") { return; }
      resultsEl.textContent = "";
      resultsEl.appendChild(el("div", "msg error", "Search failed. Please reload the page and log in again if needed."));
    });
  }

  qInput.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(search, 250);
  });

  /* ---------------- meal items ---------------- */
  function gramsOf(item) {
    var qty = parseFloat(item.qty);
    if (!isFinite(qty) || qty <= 0) { return 0; }
    if (item.unit === "g") { return qty; }
    var p = item.food.portions.filter(function (x) { return String(x.id) === item.unit; })[0];
    return p ? qty * p.grams : 0;
  }

  function nutritionOf(item) {
    var k = gramsOf(item) / 100;
    return {
      grams: gramsOf(item),
      calories: item.food.calories * k,
      protein: item.food.protein * k,
      carbs: item.food.carbs * k,
      fat: item.food.fat * k
    };
  }

  function updateTotals() {
    var t = { calories: 0, protein: 0, carbs: 0, fat: 0 };
    var valid = items.length > 0;
    items.forEach(function (item) {
      var n = nutritionOf(item);
      if (n.grams <= 0) { valid = false; }
      t.calories += n.calories; t.protein += n.protein; t.carbs += n.carbs; t.fat += n.fat;
      item.summaryEl.textContent = fmt(n.grams, 0) + " g · " + fmt(n.calories, 0) + " kcal · P " +
                                   fmt(n.protein) + "g";
    });
    document.getElementById("t-cal").textContent = fmt(t.calories, 0);
    document.getElementById("t-pro").textContent = fmt(t.protein);
    document.getElementById("t-carb").textContent = fmt(t.carbs);
    document.getElementById("t-fat").textContent = fmt(t.fat);
    itemCountEl.textContent = items.length;
    saveBtn.disabled = !valid;
  }

  function renderItems() {
    itemsEl.textContent = "";
    if (!items.length) { itemsEl.appendChild(emptyEl); }
    items.forEach(function (item, index) {
      var row = el("div", "item");
      var head = el("div", "row");
      head.appendChild(el("strong", "", item.food.name));
      var remove = el("button", "remove", "×");
      remove.type = "button";
      remove.setAttribute("aria-label", "Remove " + item.food.name);
      remove.addEventListener("click", function () {
        items.splice(index, 1);
        renderItems();
      });
      head.appendChild(remove);
      row.appendChild(head);
      if (item.food.name_bn) { row.appendChild(el("div", "hint", item.food.name_bn)); }

      var controls = el("div", "item-controls");
      var qty = el("input");
      qty.type = "number"; qty.min = "0"; qty.step = "any"; qty.value = item.qty;
      qty.setAttribute("aria-label", "Amount of " + item.food.name);
      qty.addEventListener("input", function () { item.qty = qty.value; updateTotals(); });
      var unit = el("select");
      unit.setAttribute("aria-label", "Unit for " + item.food.name);
      item.food.portions.forEach(function (p) {
        var grams = fmt(p.grams, 0) + " g";
        // many labels already contain the weight, e.g. "1 cup (158 g)"
        var o = el("option", "", p.label.indexOf(grams) !== -1 ? p.label : p.label + " (" + grams + ")");
        o.value = String(p.id);
        unit.appendChild(o);
      });
      var g = el("option", "", "grams");
      g.value = "g";
      unit.appendChild(g);
      unit.value = item.unit;
      unit.addEventListener("change", function () {
        var wasGrams = item.unit === "g";
        item.unit = unit.value;
        // keep the amount sensible when switching between servings and grams
        if (item.unit === "g" && !wasGrams) { item.qty = String(Math.round(gramsOf({ food: item.food, qty: qty.value, unit: unit.dataset.prev || item.unit }) || 100)); }
        else if (item.unit !== "g" && wasGrams) { item.qty = "1"; }
        qty.value = item.qty;
        unit.dataset.prev = item.unit;
        updateTotals();
      });
      unit.dataset.prev = item.unit;
      controls.appendChild(qty);
      controls.appendChild(unit);
      row.appendChild(controls);
      item.summaryEl = el("div", "hint");
      row.appendChild(item.summaryEl);
      itemsEl.appendChild(row);
    });
    updateTotals();
  }

  function addFood(food) {
    var existing = items.filter(function (i) { return i.food.id === food.id; })[0];
    if (existing) {
      var q = parseFloat(existing.qty) || 0;
      existing.qty = String(existing.unit === "g" ? q + 100 : q + 1);
    } else if (food.default_portion) {
      items.push({ food: food, qty: "1", unit: String(food.default_portion) });
    } else {
      items.push({ food: food, qty: "100", unit: "g" });
    }
    hideError();
    renderItems();
  }

  /* ---------------- save ---------------- */
  function showError(message) {
    errorEl.textContent = message;
    errorEl.hidden = false;
  }
  function hideError() { errorEl.hidden = true; }

  saveBtn.addEventListener("click", function () {
    hideError();
    saveBtn.disabled = true;
    var payload = {
      name: document.getElementById("meal-name").value,
      meal_type: document.getElementById("meal-type").value,
      items: items.map(function (i) {
        return { food: i.food.id, quantity: parseFloat(i.qty), unit: i.unit };
      })
    };
    fetch(saveUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
      body: JSON.stringify(payload)
    }).then(function (r) {
      var type = r.headers.get("content-type") || "";
      if (type.indexOf("json") === -1) { throw new Error("Your session may have expired. Please reload and log in again."); }
      return r.json();
    }).then(function (data) {
      if (data.ok) { window.location.href = data.redirect; return; }
      showError(data.error || "The meal could not be saved.");
      updateTotals();
    }).catch(function (e) {
      showError(e.message || "The meal could not be saved.");
      updateTotals();
    });
  });

  /* ---------------- start ---------------- */
  renderItems();
  if (root.dataset.initialQuery) {
    qInput.value = root.dataset.initialQuery;
    search();
  }
  qInput.focus();
})();
