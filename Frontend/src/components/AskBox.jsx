import { useId } from 'react';

/* The rounded question box used on Home and in the chat. */
export default function AskBox({ value, onChange, onSubmit, label, action, disabled = false, inputRef, onFocus, onBlur }) {
  const id = useId();
  const submit = (event) => {
    event?.preventDefault();
    if (value.trim() && !disabled) onSubmit(value.trim());
  };
  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };
  return (
    <form className="ask-box" onSubmit={submit}>
      <label className="sr-only" htmlFor={id}>{label}</label>
      <textarea
        id={id} ref={inputRef} rows={1} value={value} placeholder={label} autoComplete="off"
        onChange={(event) => onChange(event.target.value)} onKeyDown={onKeyDown} onFocus={onFocus} onBlur={onBlur}
      />
      <button type="submit" className="btn" disabled={disabled || !value.trim()}>{action}</button>
    </form>
  );
}
