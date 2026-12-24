import type { StudyCard } from "../api/study";

const singaporeDate = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Singapore", year: "numeric", month: "2-digit", day: "2-digit",
});

function singaporeDateString(date: Date): string {
  const parts = singaporeDate.formatToParts(date);
  const value = (type: Intl.DateTimeFormatPartTypes) => parts.find((part) => part.type === type)?.value ?? "";
  return `${value("year")}-${value("month")}-${value("day")}`;
}

export function addedOnSingaporeDay(card: StudyCard, now: Date): boolean {
  const added = new Date(card.added_at ?? card.created_at);
  return !Number.isNaN(added.getTime()) && singaporeDateString(added) === singaporeDateString(now);
}

// Anki imports HTML in text fields. Encode content before adding line breaks so
// tabs and newlines inside a card cannot create extra fields or records.
function ankiText(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/\t/g, "&#9;").replace(/\r\n|\r|\n/g, "<br>");
}

export function ankiExport(cards: StudyCard[], noDefinition: string): string {
  return cards.map((card) => {
    const word = card.language !== "en" ? card.dictionary_form || card.target_text : card.target_text;
    const front = [word, card.reading && card.reading !== word ? card.reading : ""].filter(Boolean).map(ankiText).join("<br>");
    const back = [card.definitions.length ? card.definitions.join("; ") : noDefinition, card.sentence].map(ankiText).join("<br>");
    return `${front}\t${back}`;
  }).join("\n");
}

export function downloadAnkiCards(cards: StudyCard[], noDefinition: string): void {
  const blob = new Blob([ankiExport(cards, noDefinition)], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `added-today-${singaporeDateString(new Date())}.txt`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
