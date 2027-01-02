// The credits before the people, as every part of queve writes them (docs/design/custom-services.md, 4.6): the same
// format as the portal (portal/projects/credits.py), checked against one table (credits.json, which
// portal/tests/test_credits_format.py also reads). A half, always up.
import { language, t } from "./texts";


/** An amount: two decimals at most, without trailing zeros, with the decimal and thousands separators of the language, and
 * «less than 0.01» for what costs more than 0 but would round to 0. */
export function credits(n: number): string {
  if (n > 0 && n < 0.005) return t("less than 0.01 credits");
  // A negative amount that rounds to 0 is 0, without the sign of the negative zero.
  const shown = n < 0 && n > -0.005 ? 0 : n;
  return t("{0} credits", shown.toLocaleString(language(), { maximumFractionDigits: 2, useGrouping: "always" } as Intl.NumberFormatOptions));
}

/** The part of what is left to the person this week that something would take: «4% of what you have left». Empty
 * without a limit (`left` null) and for what costs nothing. */
export function shareOfRemaining(n: number, left: number | null | undefined): string {
  if (left === null || left === undefined || !(n > 0)) return "";
  if (n > left) return t("more than what you have left");
  const percent = (n / left) * 100;
  return percent < 1 ? t("less than 1% of what you have left") : t("{0}% of what you have left", Math.round(percent));
}

/** A count as one says it: exact below 20, by fives below 100, with two significant figures above. */
export function about(n: number): number {
  if (n < 20) return Math.round(n);
  if (n < 100) return 5 * Math.round(n / 5);
  const digits = 10 ** (Math.floor(Math.log10(n)) - 1);
  return digits * Math.round(n / digits);
}

/** A number of questions of chat in words: «less than 1 question», «about 1 question», «about 90 questions» (what
 * an amount gives, with the questions per credit that the server computes with the prices of now). */
export function questions(n: number): string {
  if (n < 0.5) return t("less than 1 question");
  if (about(n) <= 1) return t("about 1 question");
  return t("about {0} questions", about(n).toLocaleString(language(), { useGrouping: "always" } as Intl.NumberFormatOptions));
}
