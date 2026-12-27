import { useEffect, useMemo, useRef, useState } from 'react';
import { create, insertMultiple, search } from '@orama/orama';

type Pkg = {
  package: { name: string; title: string; kind: string;
    description: string; author: string; licence: string;
    category: string; tags: string[]; homepage?: string;
    logo?: string; author_url?: string; publisher: string };
  source: { repository: string; ref: string };
  compatibility: { engine: string; platforms: string[] };
  policy?: { never_default?: boolean };
  versions: { version: string; distribution: string;
    artifact_url?: string; sha256?: string; notes?: string;
    signature: string }[];
};

type Publisher = { id: string; name: string; identity_url: string;
  public_key: string; trust_level: string };

const TRUST_LABEL: Record<string, string> = {
  official: 'Official publisher',
  verified: 'Verified publisher',
  community: 'Community publisher',
};

const KINDS = ['all', 'plugin', 'asset', 'module', 'template'];

export default function StoreExplorer({ packages, publishers = [], base = '' }: { packages: Pkg[]; publishers?: Publisher[]; base?: string }) {
  const publisherById = new Map(publishers.map((pub) => [pub.id, pub]));
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState('all');
  // Orama full-text index, built client-side from the same package list the
  // page already ships — no search server, works offline once loaded.
  const dbRef = useRef<Awaited<ReturnType<typeof create>> | null>(null);
  const [ready, setReady] = useState(false);
  const [ranked, setRanked] = useState<string[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const db = await create({
        schema: {
          name: 'string', title: 'string', description: 'string',
          category: 'string', author: 'string', kind: 'enum',
          tags: 'string[]',
        } as const,
      });
      await insertMultiple(db, packages.map((p) => ({
        name: p.package.name, title: p.package.title,
        description: p.package.description, category: p.package.category,
        author: p.package.author, kind: p.package.kind, tags: p.package.tags,
      })));
      if (!cancelled) { dbRef.current = db; setReady(true); }
    })();
    return () => { cancelled = true; };
  }, [packages]);

  useEffect(() => {
    const term = query.trim();
    if (!ready || !dbRef.current || term === '') { setRanked(null); return; }
    let cancelled = false;
    (async () => {
      const res = await search(dbRef.current!, {
        term,
        properties: ['title', 'name', 'tags', 'description', 'category', 'author'],
        boost: { title: 3, name: 2, tags: 2 },
        tolerance: 1,
        ...(kind !== 'all' ? { where: { kind: { eq: kind } } } : {}),
      });
      if (!cancelled) {
        setRanked(res.hits.map((h) => (h.document as { name: string }).name));
      }
    })();
    return () => { cancelled = true; };
  }, [query, kind, ready]);

  const shown = useMemo(() => {
    if (ranked !== null) {
      const byName = new Map(packages.map((p) => [p.package.name, p]));
      return ranked.map((n) => byName.get(n)).filter((p): p is Pkg => !!p);
    }
    return packages.filter((p) => kind === 'all' || p.package.kind === kind);
  }, [packages, kind, ranked]);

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
                {p.package.logo
                  ? <img className="avatar logo" src={p.package.logo}
                      alt="" loading="lazy" />
                  : <span className="avatar" aria-hidden="true">
                      {p.package.title.trim().charAt(0).toUpperCase()}
                    </span>}
                <div className="card-title">
                  <h3><a href={`${base}/packages/${p.package.name}/`}>{p.package.title}</a></h3>
                  <span className="pkg-name">{p.package.name}</span>
                </div>
                <span className={`badge kind-${p.package.kind}`}>{p.package.kind}</span>
              </div>
              <p>{p.package.description}</p>
              {(() => { const pub = publisherById.get(p.package.publisher);
                return pub ? (
                <p className="signed-line">
                  <span className={`badge signed trust-${pub.trust_level}`}
                    title="Every version is Ed25519-signed by this publisher's registered key and verified by the index validator">
                    ✓ Signed · {TRUST_LABEL[pub.trust_level] ?? pub.trust_level}
                  </span>
                </p>) : null; })()}
              <dl>
                <div><dt>Version</dt><dd>{latest.version} ({latest.distribution})</dd></div>
                <div><dt>Licence</dt><dd>{p.package.licence}</dd></div>
                <div><dt>Engine</dt><dd>{p.compatibility.engine}</dd></div>
                <div><dt>Author</dt><dd>{p.package.author_url
                  ? <a href={p.package.author_url}>{p.package.author}</a>
                  : p.package.author}</dd></div>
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
