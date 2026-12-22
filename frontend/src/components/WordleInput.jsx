import { useState, useEffect, useRef } from 'react';
import './WordleInput.css';

// Map the backend's per-letter status (#08) to a letter-box CSS class.
const STATUS_CLASS = { correct: 'correct', present: 'present', absent: 'incorrect' };

function WordleInput({ length, value, onChange, onSubmit, disabled, guessHistory }) {
  const [currentGuess, setCurrentGuess] = useState(value);
  const inputRefs = useRef([]);

  useEffect(() => {
    setCurrentGuess(value);
  }, [value]);

  useEffect(() => {
    // Focus first input on mount
    if (inputRefs.current[0] && !disabled) {
      inputRefs.current[0].focus();
    }
  }, [disabled]);

  const handleInputChange = (index, newValue) => {
    if (disabled) return;

    const char = newValue.slice(-1).toLowerCase();
    if (!/^[a-z]$/.test(char) && newValue !== '') return;

    const newGuess = currentGuess.split('');
    newGuess[index] = char;
    const updatedGuess = newGuess.join('');
    
    setCurrentGuess(updatedGuess);
    onChange(updatedGuess);

    // Auto-focus next input
    if (char && index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handleKeyDown = (index, e) => {
    if (disabled) return;

    if (e.key === 'Backspace') {
      if (!currentGuess[index] && index > 0) {
        // Move to previous box if current is empty
        inputRefs.current[index - 1]?.focus();
      }
    } else if (e.key === 'Enter' && currentGuess.length === length) {
      onSubmit(currentGuess);
    } else if (e.key === 'ArrowLeft' && index > 0) {
      inputRefs.current[index - 1]?.focus();
    } else if (e.key === 'ArrowRight' && index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handlePaste = (e) => {
    e.preventDefault();
    const pastedText = e.clipboardData.getData('text').toLowerCase().slice(0, length);
    setCurrentGuess(pastedText.padEnd(length, ''));
    onChange(pastedText.padEnd(length, ''));
    
    // Focus the next empty box or last box
    const nextEmptyIndex = Math.min(pastedText.length, length - 1);
    inputRefs.current[nextEmptyIndex]?.focus();
  };

  return (
    <div className="wordle-container">
      {guessHistory.length > 0 && (
        <div className="guess-history">
          {guessHistory.map((item, historyIndex) => {
            // Prefer the per-letter feedback (#08); fall back to whole-guess
            // colouring only if an older response had none.
            const cells =
              item.feedback ||
              item.guess.split('').map((letter) => ({
                letter,
                status: item.correct ? 'correct' : 'absent',
              }));
            return (
              <div key={historyIndex} className="guess-row history-row">
                {cells.map((cell, i) => (
                  <div
                    key={i}
                    className={`letter-box ${STATUS_CLASS[cell.status] || 'incorrect'}`}
                  >
                    {cell.letter}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}

      <div className="guess-row current-row">
        {Array.from({ length }).map((_, index) => (
          <input
            key={index}
            ref={(el) => (inputRefs.current[index] = el)}
            type="text"
            maxLength="1"
            className={`letter-box ${currentGuess[index] ? 'filled' : ''}`}
            value={currentGuess[index] || ''}
            onChange={(e) => handleInputChange(index, e.target.value)}
            onKeyDown={(e) => handleKeyDown(index, e)}
            onPaste={handlePaste}
            disabled={disabled}
          />
        ))}
      </div>

      <button
        className="submit-btn"
        onClick={() => onSubmit(currentGuess)}
        disabled={disabled || currentGuess.length !== length}
      >
        Submit Guess
      </button>
    </div>
  );
}

export default WordleInput;
