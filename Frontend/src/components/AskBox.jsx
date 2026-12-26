import { useId, useRef } from 'react';

/* The rounded question box used on Home and in the chat. */
export default function AskBox({ value, onChange, onSubmit, label, action, disabled = false, inputRef }) {
  const id = useId();
  const ownRef = useRef(null);
  const box = inputRef || ownRef;
  const submit = (event) => {
    event?.preventDefault();
    if (disabled) return;
    if (value.trim()) onSubmit(value.trim());
    else box.current?.focus();
  };
  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };
  return (
    <form className="ask-box" onSubmit={submit}>
      <label className="sr-only" htmlFor={id}>{label}</label>
      <textarea
        id={id} ref={box} rows={1} value={value} placeholder={label} autoComplete="off"
        onChange={(event) => onChange(event.target.value)} onKeyDown={onKeyDown}
      />
      <button type="submit" className="btn" disabled={disabled}>{action}</button>
    </form>
  );
}
