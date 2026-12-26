import { useId, useLayoutEffect, useRef } from 'react';

/* The native dialog traps focus, closes on Escape and gives focus back. */
export default function Dialog({ title, onClose, children, actions }) {
  const ref = useRef(null);
  const titleId = useId();

  // A layout effect closes the dialog before it leaves the page, which is when focus can still be given back.
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute('open', '');
    return () => dialog.close?.();
  }, []);

  const cancel = (event) => {
    event.preventDefault();
    onClose();
  };

  return (
    <dialog
      ref={ref} className="dialog" aria-labelledby={titleId} onCancel={cancel}
      onClick={(event) => { if (event.target === ref.current) onClose(); }}
    >
      <div className="dialog-body">
        <h2 id={titleId}>{title}</h2>
        {children}
        <div className="dialog-actions">{actions}</div>
      </div>
    </dialog>
  );
}
