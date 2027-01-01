import { render, screen } from "@testing-library/react";
import { useEffect, useState } from "react";
import { describe, expect, it } from "vitest";

// The views that the app loads with lazy() (the notebook, «Mis documentos») are transformed by Vite the first time a
// test renders them: with other tests running at once, that takes more than the second that findBy waits by default,
// and those tests failed now and then. The waits of Testing Library have a wider margin (setup.ts).
function Late({ after }: { after: number }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShown(true), after);
    return () => clearTimeout(timer);
  }, [after]);
  return shown ? <p>Ya está</p> : <p>Cargando…</p>;
}

describe("the waits of the tests", () => {
  it("find what takes more than a second to appear", async () => {
    render(<Late after={1500} />);
    expect(await screen.findByText("Ya está")).toBeInTheDocument();
  });
});
