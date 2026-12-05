import { useState } from 'react';
import { AuthProvider, useAuth } from './features/auth/AuthContext';
import { Navbar } from './components/Navbar';
import { LoginModal } from './features/auth/LoginModal';
import { EventList } from './features/events/EventList';

function MainContent() {
  const [isLoginOpen, setIsLoginOpen] = useState(false);
  useAuth();

  return (
    <div className="min-h-screen flex flex-col bg-gray-50 text-gray-900">
      <Navbar onOpenLogin={() => setIsLoginOpen(true)} />
      <main className="flex-1">
        <EventList />
      </main>
      <footer className="bg-gray-800 text-gray-300 py-4 text-center text-xs">
        <p>Junák – český skaut, z. s. • Registrační systém akcí (MVP)</p>
      </footer>
      <LoginModal isOpen={isLoginOpen} onClose={() => setIsLoginOpen(false)} />
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <MainContent />
    </AuthProvider>
  );
}
