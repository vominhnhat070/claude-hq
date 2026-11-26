import { Link } from 'react-router-dom';
import { vi } from '../i18n/vi';

export function NotFoundPage() {
  return (
    <section className="mx-auto flex max-w-md flex-col items-center gap-4 py-12 text-center">
      <h1 className="text-2xl font-bold">{vi.app.notFoundTitle}</h1>
      <p className="text-ink-soft">{vi.app.notFoundBody}</p>
      <Link
        to="/projects"
        className="inline-flex min-h-11 items-center rounded-control bg-accent px-4 font-semibold text-white hover:bg-accent-hover"
      >
        {vi.app.backToProjects}
      </Link>
    </section>
  );
}
