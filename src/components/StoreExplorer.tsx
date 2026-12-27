import { useMemo, useState } from 'react';

type Pkg = {
  package: { name: string; title: string; kind: string;
    description: string; author: string; licence: string;
    category: string; tags: string[]; homepage?: string };
  source: { repository: string; ref: string };
  compatibility: { engine: string; platforms: string[] };
  policy?: { never_default?: boolean };
  versions: { version: string; distribution: string;
    artifact_url?: string; sha256?: string; notes?: string }[];
};

const KINDS = ['all', 'plugin', 'asset', 'module', 'template'];

export default function StoreExplorer({ packages, base = '' }: { packages: Pkg[]; base?: string }) {
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState('all');
  const shown = useMemo(() => packages.filter((p) => {
    if (kind !== 'all' && p.package.kind !== kind) return false;
    const hay = [p.package.title, p.package.name, p.package.description,
      p.package.category, ...p.package.tags].join(' ').toLowerCase();
    return hay.includes(query.trim().toLowerCase());
  }), [packages, query, kind]);

  return (
    <section>
      <div className="toolbar">
        <div className="search-wrap">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
          </svg>
          <input type="search" placeholder="Search plugins, assets, modules…"
            aria-label="Search the store" value={query}
            onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="kind-tabs" role="tablist" aria-label="Package kind">
          {KINDS.map((k) => (
            <button key={k} role="tab" aria-selected={kind === k}
              className={kind === k ? 'active' : ''}
              onClick={() => setKind(k)}>{k}</button>
          ))}
        </div>
      </div>
      <p className="count">{shown.length} package{shown.length === 1 ? '' : 's'}</p>
      <div className="grid">
        {shown.map((p, i) => {
          const latest = p.versions[p.versions.length - 1];
          return (
            <article className={`card kind-${p.package.kind}`}
              key={p.package.name}
              style={{ animationDelay: `${Math.min(i, 8) * 70}ms` }}>
              <div className="card-head">
                <span className="avatar" aria-hidden="true">
                  {p.package.title.trim().charAt(0).toUpperCase()}
                </span>
                <div className="card-title">
                  <h3><a href={`${base}/packages/${p.package.name}/`}>{p.package.title}</a></h3>
                  <span className="pkg-name">{p.package.name}</span>
                </div>
                <span className={`badge kind-${p.package.kind}`}>{p.package.kind}</span>
              </div>
              <p>{p.package.description}</p>
              <dl>
                <div><dt>Version</dt><dd>{latest.version} ({latest.distribution})</dd></div>
                <div><dt>Licence</dt><dd>{p.package.licence}</dd></div>
                <div><dt>Engine</dt><dd>{p.compatibility.engine}</dd></div>
                <div><dt>Author</dt><dd>{p.package.author}</dd></div>
              </dl>
              {p.policy?.never_default && (
                <p className="warn">Restricted component — explicit opt-in only, never a default.</p>
              )}
              <div className="tags">
                {p.package.tags.map((t) => <span key={t}>{t}</span>)}
              </div>
              <div className="card-links">
                <a href={`${base}/packages/${p.package.name}/`}>Details</a>
                <a href={p.source.repository}>Source</a>
                {latest.artifact_url && <a href={latest.artifact_url}>Artifact</a>}
                {p.package.homepage && <a href={p.package.homepage}>Homepage</a>}
              </div>
            </article>
          );
        })}
      </div>
      {shown.length === 0 && <p className="empty">No packages match. Try another search.</p>}
    </section>
  );
}
