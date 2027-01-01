// What the app loads (@queve/ui-kit/load), without what there was before when the last answer was an error: a batch that is no
// longer there stops being asked for.
import { useLoad as useKitLoad, type Loaded } from "@queve/ui-kit/load";

/** What a function loads (sources/api.ts, expert/api.ts), asked again when `key` changes; null, nothing. */
export function useLoad<T>(load: (() => Promise<T>) | null, key: string): Loaded<T> {
  const found = useKitLoad(load, key);
  return found.error ? { ...found, data: null } : found;
}
