export function Loading({ children = 'Loading' }) {
  return (
    <p className="loading" role="status">
      <span className="spinner" aria-hidden="true" />{children}
    </p>
  );
}

export function LoadError({ message, onRetry }) {
  return (
    <div className="load-error" role="alert">
      <p>{message}</p>
      <button type="button" className="btn btn-quiet" onClick={onRetry}>Try again</button>
    </div>
  );
}
