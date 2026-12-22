import { useState, useEffect } from 'react';
import './App.css';
import WordleInput from './components/WordleInput';
import SourceCard from './components/SourceCard';

// Same-origin by default; set VITE_API_BASE_URL at build time to point elsewhere.
// In dev, Vite proxies /api to the backend (vite.config.js).
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';
const STRUCT_LABEL = { first_letter: 'First letter', last_letter: 'Last letter' };
const NAMES_LIST = 'source-names';

// "an 8-letter", "an 11-letter", "an 18-letter"; "a 7-letter" otherwise.
// Letter counts stay under 100, so the rule needn't go further.
const article = (n) => (String(n).startsWith('8') || n === 11 || n === 18 ? 'an' : 'a');

const post = (path, body) =>
  fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

// The puzzle number from the URL (?n=N), or null for "today".
const numberFromUrl = () => {
  const n = new URLSearchParams(window.location.search).get('n');
  return n != null && /^\d+$/.test(n) ? parseInt(n, 10) : null;
};

// Branding palette keys are CSS custom properties without the leading "--"
// (accent, accent-500, danger, mark, ...); anything unset keeps index.css's default.
const applyPalette = (palette) => {
  for (const [key, value] of Object.entries(palette || {})) {
    document.documentElement.style.setProperty(`--${key}`, value);
  }
};

function App() {
  const [site, setSite] = useState(null); // branding + hint schema
  const [structure, setStructure] = useState(null); // static puzzle shape
  const [session, setSession] = useState(null); // live economy state
  const [token, setToken] = useState(null);
  const [names, setNames] = useState([]);
  const [number, setNumber] = useState(null); // current puzzle #
  const [latestNumber, setLatestNumber] = useState(null); // today's # (highest playable)
  const [guess, setGuess] = useState('');
  const [guessHistory, setGuessHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    (async () => {
      const info = await loadSite();
      if (info) load(numberFromUrl(), info);
    })();
    const onPop = () => load(numberFromUrl()); // browser back/forward
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadSite = async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/site`);
      if (!resp.ok) throw new Error(`status ${resp.status}`);
      const info = await resp.json();
      setSite(info);
      applyPalette(info.palette);
      document.title = info.tagline ? `${info.title} — ${info.tagline}` : info.title;
      const nr = await fetch(`${API_BASE_URL}/names`);
      if (nr.ok) setNames((await nr.json()).names || []);
      return info;
    } catch (err) {
      console.error(err);
      setError("Couldn't reach the puzzle server. Is the backend running?");
      setLoading(false);
      return null;
    }
  };

  const tokenKey = (info = site) => `${info.slug}_token`;

  const applyState = (data, info = site) => {
    setSession(data);
    if (data.token) {
      setToken(data.token);
      localStorage.setItem(tokenKey(info), data.token);
    }
  };

  // Load a puzzle: n == null → today, else archive #n. `info` is passed on the
  // first load, before the `site` state has settled.
  const load = async (n, info = site) => {
    try {
      setLoading(true);
      setError(null);
      const resp =
        n == null
          ? await fetch(`${API_BASE_URL}/daily`)
          : await fetch(`${API_BASE_URL}/puzzle/${n}`);
      if (resp.status === 404) {
        setError(n == null ? 'No puzzle is scheduled for today.' : `Puzzle #${n} not found.`);
        return;
      }
      if (!resp.ok) throw new Error(`status ${resp.status}`);
      const struct = await resp.json();
      setStructure(struct);
      setNumber(struct.number);
      setLatestNumber(struct.latest_number);
      setGuess('');
      setGuessHistory([]);

      const sessResp = await post('/daily/session', {
        token: localStorage.getItem(tokenKey(info)),
        n: struct.number,
      });
      applyState(await sessResp.json(), info);
    } catch (err) {
      console.error(err);
      setError("Couldn't reach the puzzle server. Is the backend running?");
    } finally {
      setLoading(false);
    }
  };

  // Navigate to a puzzle (null → today/Last), syncing the URL (?n=N).
  const navigate = (n) => {
    const target = n === latestNumber ? null : n; // today gets a clean URL
    const url = new URL(window.location);
    if (target == null) url.searchParams.delete('n');
    else url.searchParams.set('n', String(target));
    window.history.pushState({}, '', url);
    load(target);
  };

  const goRandom = async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/puzzle/random`);
      if (resp.ok) navigate((await resp.json()).number);
    } catch (err) {
      console.error(err);
    }
  };

  const reveal = async (target, type, key) => {
    const resp = await post('/daily/reveal', { token, n: number, target, type, key });
    if (resp.ok) applyState(await resp.json());
  };

  const submitWord = async (value) => {
    const word = session?.targets?.word;
    if (!structure || word?.closed) return;
    if (value.length !== structure.targets.word.letter_count) return;
    const resp = await post('/daily/guess', { token, n: number, guess: value });
    const data = await resp.json();
    setGuessHistory((h) => [...h, { guess: value, correct: data.correct, feedback: data.feedback }]);
    applyState(data);
    if (!data.correct) setGuess('');
  };

  const submitSource = async (value, inputTarget) => {
    const resp = await post('/daily/guess/source', {
      token,
      n: number,
      guess: value,
      target: inputTarget,
    });
    const data = await resp.json();
    applyState(data);
    return data.matched;
  };

  const title = site?.title ?? '';
  const footer = site && (
    <footer className="app-footer">
      {site.attribution && (
        <p>
          <a href={site.attribution.url} target="_blank" rel="noopener noreferrer">
            {site.attribution.text}
          </a>
        </p>
      )}
      {site.disclaimer && <p className="disclaimer">{site.disclaimer}</p>}
    </footer>
  );

  if (loading) {
    return <div className="app"><div className="loading">Loading puzzle…</div></div>;
  }
  if (error) {
    return (
      <div className="app">
        <header className="app-header"><h1>{title}</h1></header>
        <div className="loading">
          {error} <a href="/">Back to today</a>
        </div>
        {footer}
      </div>
    );
  }

  const { word_label: wordLabel, source_label: sourceLabel, source_plural: sourcePlural } = site;
  const word = session.targets.word;
  const wordShape = structure.targets.word;
  const structCost = structure.economy.structural_reveal_cost;
  const allSolved = Object.values(session.targets).every((t) => t.closed);
  const isToday = number === latestNumber;
  // Session-checked images (a bought image hint, artwork once solved). The URL
  // carries no name or id — only the puzzle, the session and the slot.
  const artUrl = (target, kind) =>
    `${API_BASE_URL}/daily/art?${new URLSearchParams({ n: String(number), token, target, kind })}`;

  const card = (position, n) => (
    <SourceCard
      label={`${sourceLabel} ${n}`}
      sourceLabel={sourceLabel}
      position={position}
      schema={site.hints}
      offered={structure.targets[`${position}_source`].revealable_fields}
      state={session.targets[position]}
      onReveal={(type, key) => reveal(position, type, key)}
      onGuess={(name) => submitSource(name, position)}
      namesListId={NAMES_LIST}
      artUrl={(kind) => artUrl(position, kind)}
    />
  );

  return (
    <div className="app">
      <header className="app-header">
        <h1>{title}</h1>
        <p className="subtitle">
          Blend the two source {sourcePlural} into {article(wordShape.letter_count)} {wordShape.letter_count}-letter {wordLabel}.
        </p>
        <div className="scoreboard">
          <span className="bank">Bank {session.bank}</span>
          <span className="score">Score {session.score}</span>
        </div>
        <nav className="puzzle-nav">
          <button onClick={() => navigate(1)} disabled={number <= 1}>⏮ First</button>
          <button onClick={() => navigate(number - 1)} disabled={number <= 1}>‹ Prev</button>
          <button onClick={goRandom}>🎲 Random</button>
          <span className="puzzle-no">#{number}{isToday ? ' · Today' : ''}</span>
          <button onClick={() => navigate(number + 1)} disabled={isToday}>Next ›</button>
          <button onClick={() => navigate(null)} disabled={isToday}>Last ⏭</button>
        </nav>
      </header>

      <details className="legend">
        <summary>How to play</summary>
        <div className="legend-body">
          <p>
            A <strong>{wordLabel}</strong> blends the names of two {sourcePlural} into one
            word at a shared sound. There are <strong>three things to guess</strong>:
            the two source {sourcePlural} and the blended word.
          </p>
          <ul>
            <li>
              <strong>Bank &amp; score.</strong> You start with a bank. Buying hints
              and wrong guesses spend from a target's value; solving a target banks
              what's left of it into your score. Drain a target to 0 and it reveals
              its answer (no points).
            </li>
            <li>
              <strong>Hints.</strong> Reveal facts about a source, or the
              {' '}{wordLabel}'s first/last letter — each costs points. The letter
              count is free.
            </li>
            <li>
              <strong>Typing.</strong> Letters only — no spaces, hyphens, or symbols.
            </li>
            <li>
              <strong>Archive.</strong> Use First/Prev/Random/Next to play past
              puzzles — they're practice. Last returns to today.
            </li>
          </ul>
        </div>
      </details>

      <main className="game-container">
        <div className="wordle-section">
          <WordleInput
            length={wordShape.letter_count}
            value={guess}
            onChange={setGuess}
            onSubmit={submitWord}
            disabled={word.closed}
            guessHistory={guessHistory}
          />

          {word.closed ? (
            <div className={`result-message ${word.locked ? 'correct' : 'incorrect'}`}>
              {word.locked
                ? `🎉 Solved: ${word.answer}`
                : `❌ Out of points — the answer was “${word.answer}”`}
            </div>
          ) : (
            <div className="reveal-panel word-reveals">
              {wordShape.structural_reveals.map((k) =>
                k in word.revealed ? (
                  <span className="revealed-cue" key={k}>
                    {STRUCT_LABEL[k]}: {String(word.revealed[k]).toUpperCase()}
                  </span>
                ) : (
                  <button className="reveal-btn" key={k} onClick={() => reveal('word', 'structural', k)}>
                    {STRUCT_LABEL[k]} ({structCost})
                  </button>
                )
              )}
              <button className="reveal-btn answer" onClick={() => reveal('word', 'answer')}>
                Reveal word (forfeit)
              </button>
            </div>
          )}
        </div>

        <div className="source-cards">
          {card('left', 1)}
          <div className="plus-sign">+</div>
          {card('right', 2)}
        </div>

        {allSolved && (
          <p className="subtitle">
            Final score {session.score}.{' '}
            {isToday ? 'Come back tomorrow for a new puzzle!' : 'Nice — try another from the archive!'}
          </p>
        )}
      </main>

      {footer}

      <datalist id={NAMES_LIST}>
        {names.map((n) => (
          <option key={n} value={n} />
        ))}
      </datalist>
    </div>
  );
}

export default App;
