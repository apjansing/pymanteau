import { useState } from 'react';
import './SourceCard.css';

// List hints arrive as arrays; everything else is shown verbatim.
const fmt = (v) => (Array.isArray(v) ? v.join(', ') : String(v));

// Group the site's text/list hints into sections, in schema order.
const sectionsOf = (schema) => {
  const sections = [];
  for (const h of schema) {
    if (h.kind !== 'text' && h.kind !== 'list') continue;
    const title = h.section || 'Hints';
    let s = sections.find((x) => x.title === title);
    if (!s) sections.push((s = { title, hints: [] }));
    s.hints.push(h);
  }
  return sections;
};

function BuyButton({ hint, onReveal, wide = false }) {
  return (
    <button
      className={`hint-buy ${wide ? 'wide' : ''}`}
      onClick={() => onReveal('field', hint.key)}
      aria-label={`Reveal ${hint.label} for ${hint.cost} points`}
    >
      Reveal <span className="hint-price">{hint.cost}</span>
    </button>
  );
}

// One source guess target: an autocomplete name guess, the site's hints for
// sale, and an answer reveal, all spending from the bank. The card is a *known
// shape* — every hint row renders whether bought, buyable or withheld, so rows
// never jump as you buy and the two cards line up. `artUrl(kind)` builds the
// session-checked image URL.
function SourceCard({ label, sourceLabel, position, schema, offered, state, onReveal, onGuess, namesListId, artUrl }) {
  const [value, setValue] = useState('');
  const [wrong, setWrong] = useState(false);
  // Collapsing folds away the hints (and a solved card's artwork) but keeps the
  // guess box, so you can still answer — it's for scrolling past a long card.
  const [collapsed, setCollapsed] = useState(false);

  if (!state) return null;
  const { closed, locked, remaining, revealed, answer, has_art: hasArt } = state;

  const submitGuess = async () => {
    const name = value.trim();
    if (!name) return;
    const matched = await onGuess(name); // which target locked, or null
    setValue('');
    setWrong(matched !== position);
  };

  const shown = (h) => offered.includes(h.key) || h.key in revealed;
  const images = schema.filter((h) => h.kind === 'image' && shown(h));
  const prose = schema.filter((h) => h.kind === 'prose' && shown(h));

  return (
    <div className={`source-card ${position} ${closed ? 'locked' : ''}`}>
      <button
        type="button"
        className="source-header"
        onClick={() => setCollapsed((c) => !c)}
        aria-expanded={!collapsed}
        aria-controls={`${position}-card-body`}
      >
        <h2 className="source-name">{closed ? `${locked ? '✓ ' : ''}${answer}` : label}</h2>
        <span className="worth">
          {closed ? (locked ? 'Solved!' : 'Out of points') : `Worth ${remaining}`}
          <span className={`chevron ${collapsed ? 'collapsed' : ''}`} aria-hidden="true">▾</span>
        </span>
      </button>

      {closed && hasArt && !collapsed && (
        <div className="source-media revealed">
          <img className="source-art" src={artUrl('art')} alt={answer} />
        </div>
      )}

      {!closed && (
        <>
          <div className="source-guess">
            <input
              type="text"
              list={namesListId}
              value={value}
              placeholder={`Name this ${sourceLabel}…`}
              onChange={(e) => {
                setValue(e.target.value);
                setWrong(false);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') submitGuess();
              }}
            />
            <button onClick={submitGuess} disabled={!value.trim()}>
              Guess
            </button>
            {wrong && <span className="source-wrong">Not this one</span>}
          </div>

          {!collapsed && (
            <div id={`${position}-card-body`}>
              {images.map((h) => {
                const bought = h.key in revealed;
                return (
                  <div className={`source-media ${bought ? 'bought' : ''}`} key={h.key}>
                    {bought ? (
                      // Prepared on the server, so there's nothing to un-filter here.
                      <img className="source-silhouette" src={artUrl(h.key)} alt={`${h.label} of ${label}`} />
                    ) : (
                      <>
                        <span className="media-prompt" aria-hidden="true">?</span>
                        <span className="media-caption">{h.label}</span>
                        <BuyButton hint={h} onReveal={onReveal} />
                      </>
                    )}
                  </div>
                );
              })}

              <div className="hint-sections">
                {sectionsOf(schema).map(({ title, hints }) => (
                  <section className="hint-section" key={title} aria-label={title}>
                    <h3 className="hint-section-title">{title}</h3>
                    {/* A definition list: label/value pairs that screen readers
                        announce together. */}
                    <dl className="hint-table">
                      {hints.map((h) => (
                        <div className="hint-row" key={h.key}>
                          <dt className="hint-label">{h.label}</dt>
                          <dd className="hint-value">
                            {h.key in revealed ? (
                              <span className="hint-known">{fmt(revealed[h.key])}</span>
                            ) : offered.includes(h.key) ? (
                              <BuyButton hint={h} onReveal={onReveal} />
                            ) : (
                              // Shown rather than hidden so the cards stay aligned.
                              <span
                                className="hint-absent"
                                title={`Not offered: this ${sourceLabel} has no value here, or it would give the answer away`}
                              >
                                —
                              </span>
                            )}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </section>
                ))}
              </div>

              {prose.map((h) => {
                const bought = h.key in revealed;
                return (
                  <div className={`prose-hint ${bought ? 'bought' : ''}`} key={h.key}>
                    <div className="prose-hint-label">{h.label}</div>
                    {bought ? (
                      <blockquote className="prose-hint-text">{revealed[h.key]}</blockquote>
                    ) : (
                      <BuyButton hint={h} onReveal={onReveal} wide />
                    )}
                  </div>
                );
              })}

              <div className="reveal-panel">
                <button className="reveal-btn answer" onClick={() => onReveal('answer')}>
                  Reveal {sourceLabel} (forfeit)
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default SourceCard;
