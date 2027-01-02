// What the viewer opens.
import type { Source } from "../chat/types";

/** Where a citation or a document opens in the viewer. */
export interface ViewerTarget {
  /** The address of the expert of the document (another one of the project, when asking all). */
  base: string;
  doc: string;
  chunk: number | null;
  /** An element of the conversion (el), when the citation is not of an indexed fragment. */
  element?: string | null;
  page: number | null;
  anchor: string;
  /** The citations of the answer it came from, to go from one to the next. */
  citations?: Source[];
  index?: number;
}
