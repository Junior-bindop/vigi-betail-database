const apiStatus = document.querySelector("#api-status");

async function requestJson(path, options) {
  const response = await fetch(path, options);
  const responseText = await response.text();
  let data;

  try {
    data = responseText ? JSON.parse(responseText) : {};
  } catch {
    throw new Error(`Réponse illisible de l’API (HTTP ${response.status}).`);
  }

  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `Erreur HTTP ${response.status}`;
    throw new Error(detail);
  }

  return data;
}

function showMessage(target, message, isError = false) {
  const element = document.createElement("p");
  element.className = isError ? "message is-error" : "message";
  element.textContent = message;
  target.replaceChildren(element);
}

function makeDetail(label, value) {
  const item = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  term.textContent = label;
  description.textContent = value || "Non renseigné";
  item.append(term, description);
  return item;
}

function renderAnimal(target, animal) {
  const card = document.createElement("section");
  card.className = "animal-card";

  const top = document.createElement("div");
  top.className = "animal-card-top";
  const id = document.createElement("strong");
  id.textContent = animal.id || animal._id || "Animal";

  const badge = document.createElement("span");
  badge.className = "status-badge";
  badge.textContent = animal.statut_sanitaire || "Statut inconnu";
  if (animal.statut_sanitaire === "INFECTE") {
    badge.classList.add("is-infected");
  }
  top.append(id, badge);

  const details = document.createElement("dl");
  details.className = "animal-details";
  details.append(
    makeDetail("Espèce", animal.espece),
    makeDetail("Éleveur", animal.eleveur_id),
    makeDetail("Date de naissance", animal.date_naissance),
    makeDetail("Source", animal.source),
  );
  card.append(top, details);
  target.replaceChildren(card);
}

function renderTable(target, summaryText, columns, rows, emptyText) {
  target.replaceChildren();

  const summary = document.createElement("p");
  summary.className = "market-summary";
  summary.textContent = summaryText;
  target.append(summary);

  if (rows.length === 0) {
    const empty = document.createElement("p");
    empty.className = "message";
    empty.textContent = emptyText;
    target.append(empty);
    return;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "table-wrap";
  const table = document.createElement("table");
  table.className = "contacts-table";
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");

  for (const [label] of columns) {
    const heading = document.createElement("th");
    heading.scope = "col";
    heading.textContent = label;
    headerRow.append(heading);
  }
  head.append(headerRow);

  const body = document.createElement("tbody");
  for (const item of rows) {
    const row = document.createElement("tr");
    for (const [, key] of columns) {
      const cell = document.createElement("td");
      cell.textContent = item[key] ?? "—";
      row.append(cell);
    }
    body.append(row);
  }

  table.append(head, body);
  wrapper.append(table);
  target.append(wrapper);
}

function connectQueryForm(formSelector, targetSelector, handler) {
  document.querySelector(formSelector).addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const target = document.querySelector(targetSelector);
    const button = form.querySelector("button");
    const originalLabel = button.innerHTML;

    button.disabled = true;
    button.textContent = "Chargement…";
    try {
      await handler(new FormData(form), target);
    } catch (error) {
      showMessage(target, error.message || "La requête a échoué.", true);
    } finally {
      button.disabled = false;
      button.innerHTML = originalLabel;
    }
  });
}

async function checkApiStatus() {
  try {
    const data = await requestJson("/");
    apiStatus.classList.remove("is-offline");
    apiStatus.classList.add("is-online");
    apiStatus.lastChild.textContent = ` ${data.statut || "API en ligne"}`;
  } catch {
    apiStatus.classList.remove("is-online");
    apiStatus.classList.add("is-offline");
    apiStatus.lastChild.textContent = " API indisponible";
  }
}

document.querySelector("#animal-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const target = document.querySelector("#animal-result");
  const button = form.querySelector("button");
  const animalId = new FormData(form).get("animal_id").trim();

  button.disabled = true;
  button.textContent = "Recherche…";
  try {
    const animal = await requestJson(`/animaux/${encodeURIComponent(animalId)}`);
    renderAnimal(target, animal);
  } catch (error) {
    showMessage(target, error.message || "Impossible de consulter cet animal.", true);
  } finally {
    button.disabled = false;
    button.innerHTML = 'Rechercher <span aria-hidden="true">→</span>';
  }
});

document.querySelector("#market-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const target = document.querySelector("#market-result");
  const button = form.querySelector("button");
  const marketId = new FormData(form).get("marche_id").trim();

  button.disabled = true;
  button.textContent = "Recherche…";
  try {
    const data = await requestJson(`/marches/${encodeURIComponent(marketId)}/animaux`);
    renderTable(
      target,
      `${data.total_animaux} animal(aux) distinct(s) trouvé(s) au marché ${data.marche_id}.`,
      [["Animal", "animal_id"], ["Espèce", "espece"], ["Statut", "statut_sanitaire"]],
      data.animaux,
      "Aucun animal n’a encore fréquenté ce marché.",
    );
  } catch (error) {
    showMessage(target, error.message || "Impossible de consulter ce marché.", true);
  } finally {
    button.disabled = false;
    button.innerHTML = 'Rechercher <span aria-hidden="true">→</span>';
  }
});

connectQueryForm("#exposure-market-form", "#market-exposure-result", async (values, target) => {
  const marketId = values.get("marche_id").trim();
  const windowDays = values.get("fenetre_jours");
  const data = await requestJson(
    `/marches/${encodeURIComponent(marketId)}/expositions?fenetre_jours=${encodeURIComponent(windowDays)}`,
  );
  renderTable(
    target,
    `${data.total_expositions} exposition(s) trouvée(s) à ${data.marche_id}, fenêtre de ${data.fenetre_jours} jour(s).`,
    [["Animal infecté", "animal_infecte"], ["Animal exposé", "animal_expose"], ["Marché", "marche_id"], ["Date", "date_visite"]],
    data.expositions,
    "Aucune exposition détectée pour ce marché et cette fenêtre.",
  );
});

connectQueryForm("#history-form", "#history-result", async (values, target) => {
  const animalId = values.get("animal_id").trim();
  const data = await requestJson(`/animaux/${encodeURIComponent(animalId)}/mouvements`);
  renderTable(
    target,
    `${data.total_mouvements} mouvement(s) trouvé(s) pour ${data.animal_id}.`,
    [["Date", "date"], ["Marché", "marche_id"], ["Mouvement", "mouvement_id"], ["Clé", "cle_idempotence"]],
    data.mouvements,
    "Aucun mouvement enregistré pour cet animal.",
  );
});

connectQueryForm("#animal-exposure-form", "#animal-exposure-result", async (values, target) => {
  const animalId = values.get("animal_id").trim();
  const windowDays = values.get("fenetre_jours");
  const data = await requestJson(
    `/animaux/${encodeURIComponent(animalId)}/expositions?fenetre_jours=${encodeURIComponent(windowDays)}`,
  );
  if (data.statut_sanitaire !== "INFECTE") {
    showMessage(target, `${data.animal_id} est ${data.statut_sanitaire.toLowerCase()} : aucune recherche d’exposition n’est nécessaire.`);
    return;
  }
  renderTable(
    target,
    `${data.total_expositions} contact(s) trouvé(s) pour ${data.animal_id}, fenêtre de ${data.fenetre_jours} jour(s).`,
    [["Animal exposé", "animal_expose"], ["Marché", "marche_id"], ["Date", "date_visite"]],
    data.expositions,
    "Aucun animal exposé trouvé pour cet animal.",
  );
});

connectQueryForm("#visits-form", "#visits-result", async (values, target) => {
  const params = new URLSearchParams({
    date_debut: values.get("date_debut"),
    date_fin: values.get("date_fin"),
  });
  const marketId = values.get("marche_id").trim();
  const data = await requestJson(`/marches/${encodeURIComponent(marketId)}/visites?${params}`);
  showMessage(
    target,
    `${data.nombre_visites} passage(s) pour ${data.marche_id}, du ${data.date_debut} au ${data.date_fin} inclus.`,
  );
});

connectQueryForm("#farmer-form", "#farmer-result", async (values, target) => {
  const farmerId = values.get("eleveur_id").trim();
  const data = await requestJson(`/eleveurs/${encodeURIComponent(farmerId)}/animaux`);
  renderTable(
    target,
    `${data.total_animaux} animal(aux) associé(s) à ${data.eleveur_id}.`,
    [["Identifiant", "id"], ["Espèce", "espece"], ["Statut", "statut_sanitaire"], ["Naissance", "date_naissance"]],
    data.animaux,
    "Aucun animal associé à cet éleveur.",
  );
});

connectQueryForm("#farmer-stats-form", "#farmer-stats-result", async (_values, target) => {
  const data = await requestJson("/statistiques/animaux-par-eleveur");
  renderTable(
    target,
    `Répartition calculée pour ${data.total_eleveurs} éleveur(s).`,
    [["Éleveur", "eleveur_id"], ["Nombre d’animaux", "nombre_animaux"]],
    data.resultats,
    "Aucune donnée d’élevage disponible.",
  );
});

connectQueryForm("#market-stats-form", "#market-stats-result", async (_values, target) => {
  const data = await requestJson("/statistiques/mouvements-par-marche");
  renderTable(
    target,
    `Mouvements agrégés pour ${data.total_marches} marché(s).`,
    [["Marché", "marche_id"], ["Nombre de mouvements", "nombre_mouvements"]],
    data.resultats,
    "Aucun mouvement enregistré.",
  );
});

let pendingMovementKey = null;
let pendingMovementFingerprint = null;

document.querySelector("#movement-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const target = document.querySelector("#movement-result");
  const button = form.querySelector("button");
  const values = new FormData(form);
  const movementDate = new Date(values.get("date"));
  const payload = {
    animal_id: values.get("animal_id").trim(),
    marche_id: values.get("marche_id").trim(),
    date: movementDate.toISOString(),
  };
  const farmerId = values.get("eleveur_id").trim();
  if (farmerId) {
    payload.eleveur_id = farmerId;
  }

  const fingerprint = JSON.stringify(payload);
  if (fingerprint !== pendingMovementFingerprint) {
    pendingMovementFingerprint = fingerprint;
    pendingMovementKey = crypto.randomUUID();
  }

  button.disabled = true;
  button.textContent = "Envoi…";
  try {
    const result = await requestJson("/mouvements", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": pendingMovementKey,
      },
      body: JSON.stringify(payload),
    });
    const status = result.statut || "pending";
    const createdText = result.created ? "Mouvement ajouté à l’outbox." : "Déclaration déjà reçue (idempotence confirmée).";
    showMessage(target, `${createdText} Référence : ${result.mouvement_id} · Statut : ${status}.`);
    pendingMovementKey = null;
    pendingMovementFingerprint = null;
  } catch (error) {
    showMessage(target, error.message || "Impossible d’enregistrer le mouvement. Une nouvelle tentative réutilisera la même clé.", true);
  } finally {
    button.disabled = false;
    button.innerHTML = 'Déclarer le mouvement <span aria-hidden="true">→</span>';
  }
});

const dateInput = document.querySelector("#movement-date");
const currentLocalDate = new Date();
currentLocalDate.setMinutes(currentLocalDate.getMinutes() - currentLocalDate.getTimezoneOffset());
dateInput.value = currentLocalDate.toISOString().slice(0, 16);
checkApiStatus();
