// An icon of the portal (config/site/icons.svg), as the templates write it.
export function Icon({ name }: { name: string }) {
  return <svg className="i" aria-hidden="true"><use href={`/site/icons.svg#i-${name}`} /></svg>;
}
