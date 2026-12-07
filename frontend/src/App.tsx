import { useState } from 'react';
import { useAuth, AuthProvider } from './features/auth/AuthContext';
import { Navbar } from './components/Navbar';
import { LoginModal } from './features/auth/LoginModal';
import { EventList } from './features/events/EventList';
import { UserProfileView } from './components/UserProfileView';

function ProtectedRoute({ children, onRequireLogin }: { children: React.ReactNode; onRequireLogin: () => void }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="p-8 text-center text-gray-600">Načítám...</div>;
  }
  if (!user) {
    return (
      <div className="max-w-md mx-auto mt-16 p-8 bg-white rounded-lg shadow border border-gray-200 text-center">
        <h2 className="text-xl font-bold text-red-700 mb-2">Vyžadováno přihlášení</h2>
        <p className="text-sm text-gray-600 mb-6">Tato sekce je přístupná pouze přihlášeným uživatelům. Prosím přihlaste se přes skautIS.</p>
        <button
          onClick={onRequireLogin}
          className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-4 py-2 rounded shadow transition text-sm"
        >
          Přihlásit přes skautIS (simulace)
        </button>
      </div>
    );
  }
  return <>{children}</>;
}

function MainContent() {
  const [isLoginOpen, setIsLoginOpen] = useState(false);
  const [view, setView] = useState<'events' | 'profile'>('events');

  return (
    <div className="min-h-screen flex flex-col bg-gray-50 text-gray-900">
      <Navbar onOpenLogin={() => setIsLoginOpen(true)} onViewChange={setView} currentView={view} />
      <main className="flex-1">
        {view === 'events' && <EventList />}
        {view === 'profile' && (
          <ProtectedRoute onRequireLogin={() => setIsLoginOpen(true)}>
            <UserProfileView />
          </ProtectedRoute>
        )}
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
