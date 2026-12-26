import { useState } from 'react';
import Dialog from './Dialog';
import { errorMessage } from '../lib/format';

/* `onConfirm` returns a promise. The dialog stays open and explains itself if it fails. */
export default function ConfirmDialog({ title, children, confirmLabel, onConfirm, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const confirm = async () => {
    setBusy(true);
    setError('');
    try {
      await onConfirm();
      onClose();
      // The button that opened this may be gone with the item it deleted.
      requestAnimationFrame(() => {
        if (document.activeElement === document.body) document.getElementById('main')?.focus({ preventScroll: true });
      });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={title} onClose={onClose}
      actions={(
        <>
          <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
          <button type="button" className="btn" onClick={confirm} disabled={busy}>{busy ? 'Working' : confirmLabel}</button>
        </>
      )}
    >
      <div>{children}</div>
      {error && <p className="error-text" role="alert">{error}</p>}
    </Dialog>
  );
}
