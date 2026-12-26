import { useTitle } from '../lib/hooks';
import ReadPage from './ReadPage';

export default function Read() {
  useTitle('Read a book');
  return <ReadPage />;
}
