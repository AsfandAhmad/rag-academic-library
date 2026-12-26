import { useState } from 'react';
import { submitFeedback } from '../apis/axios';
import { errorMessage } from '../lib/format';
import Icon from './Icon';

export default function FeedbackBtn({ queryId }) {
  const [state, setState] = useState('idle');
  const [error, setError] = useState('');

  const send = async (rating) => {
    setState('sending');
    setError('');
    try {
      await submitFeedback(queryId, rating);
      setState('sent');
    } catch (err) {
      setError(errorMessage(err, 'Your feedback was not saved. Please try again.'));
      setState('idle');
    }
  };

  if (state === 'sent') return <p className="feedback" role="status">Thank you for your feedback.</p>;
  return (
    <div className="feedback" role="group" aria-label="Rate this answer">
      <span>Was this helpful?</span>
      <button type="button" className="chip" onClick={() => send(1)} disabled={state === 'sending'}><Icon name="up" />Helpful</button>
      <button type="button" className="chip" onClick={() => send(0)} disabled={state === 'sending'}><Icon name="down" />Not helpful</button>
      {error && <span className="error-text" role="alert">{error}</span>}
    </div>
  );
}
