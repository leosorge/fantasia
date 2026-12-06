export function reviewFromHash(hash, feed) {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  if (!params.has("review")) return null;
  const key = params.get("review");
  const choice = params.get("choice");
  const before = params.get("current");
  const alternative = params.get("alternative");
  if (!/^[a-f0-9]{64}$/.test(key) || !["keep", "choose", "custom"].includes(choice)
      || [...params.keys()].length !== 4
      || !alternative || [...alternative].length > 56 || /[\r\n\x00-\x1f]/.test(alternative)) {
    return {error:"Link di revisione non valido."};
  }
  const card = feed.find(item => item.key === key);
  if (!card || card.title !== before || card.format_code !== "1" || !card.source_archived
      || card.output_language !== "it") {
    return {error:"La scheda è cambiata o non è più online. Questo link non propone più modifiche."};
  }
  return {key, choice, alternative};
}
