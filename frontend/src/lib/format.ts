export const MAKAUT_BRANCHES = [
  "CSE",
  "AIML",
  "IT",
  "ECE",
  "IOT",
  "CS",
  "CSBS",
  "DS",
  "EE",
  "ME",
  "CE",
] as const;

export function formatOrdinalSemester(sem: number): string {
  const mod10 = sem % 10;
  const mod100 = sem % 100;
  if (mod10 === 1 && mod100 !== 11) return `${sem}st Sem`;
  if (mod10 === 2 && mod100 !== 12) return `${sem}nd Sem`;
  if (mod10 === 3 && mod100 !== 13) return `${sem}rd Sem`;
  return `${sem}th Sem`;
}
