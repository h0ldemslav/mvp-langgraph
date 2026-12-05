import { useState } from 'react';

export default function DummyComponent() {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <div className="p-4">
      <span className={isOpen ? 'block' : 'hidden'}>Dummy</span>
      <button onClick={() => setIsOpen(!isOpen)}>Toggle</button>
    </div>
  );
}
