import { Component } from 'react';

/* `silent` drops the broken part (decoration); otherwise the reader gets a way to recover. */
export default class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error) {
    console.error(error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    if (this.props.silent) return null;
    return (
      <section className="panel notice" role="alert">
        <h1>This page did not load</h1>
        <p>Your books and chats are safe. Reload the page to try again.</p>
        <button type="button" className="btn" onClick={() => window.location.reload()}>Reload the page</button>
      </section>
    );
  }
}
