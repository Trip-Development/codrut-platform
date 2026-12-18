// Plicul 282-A: ziua și ora din șirurile locale pe care le dă serverul („YYYY-MM-DDTHH:MM”, deja
// în ora României). Fără calcule de fus aici: serverul le-a făcut o singură dată.
const LUNI = [
  "ianuarie", "februarie", "martie", "aprilie", "mai", "iunie",
  "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie",
];

/** „2027-01-19T23:59” → „19 ianuarie”. */
export function ziua(local: string): string {
  const [, luna, zi] = local.slice(0, 10).split("-");
  return `${Number(zi)} ${LUNI[Number(luna) - 1] ?? ""}`.trim();
}

/** „2027-01-12T09:00” → „09:00”. */
export function ora(local: string): string {
  return local.slice(11, 16);
}
