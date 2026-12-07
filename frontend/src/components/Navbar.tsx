import { useAuth } from '../features/auth/AuthContext';

export function Navbar({ onOpenLogin, onViewChange, currentView }: { onOpenLogin: () => void; onViewChange: (view: 'events' | 'profile') => void; currentView: string }) {
  const { user, logout } = useAuth();

  return (
    <header className="bg-emerald-800 text-white shadow-md">
      <div className="max-w-7xl mx-auto px-4 py-3 flex justify-between items-center">
        <div className="flex items-center space-x-6">
          <div className="flex items-center space-x-3 cursor-pointer" onClick={() => onViewChange('events')}>
            <span className="text-2xl" role="img" aria-label="Skautský liliový symbol">⚜️</span>
            <div>
              <h1 className="text-lg font-bold tracking-tight">Junák – český skaut</h1>
              <p className="text-xs text-emerald-200">Registrační systém akcí</p>
            </div>
          </div>
          <nav className="hidden md:flex space-x-4 text-sm font-medium">
            <button
              onClick={() => onViewChange('events')}
              className={`hover:text-emerald-200 transition ${currentView === 'events' ? 'underline decoration-amber-400 decoration-2' : ''}`}
            >
              Seznam akcí
            </button>
            {user && (
              <button
                onClick={() => onViewChange('profile')}
                className={`hover:text-emerald-200 transition ${currentView === 'profile' ? 'underline decoration-amber-400 decoration-2' : ''}`}
              >
                Můj profil
              </button>
            )}
          </nav>
        </div>
        <div className="flex items-center space-x-4">
          {user ? (
            <div className="flex items-center space-x-3">
              <span className="text-sm font-medium">
                {user.firstName} {user.lastName} {user.roles.includes('admin') && '(Admin)'}
              </span>
              <button
                onClick={logout}
                className="bg-emerald-700 hover:bg-emerald-600 text-white px-3 py-1.5 rounded text-sm font-medium transition"
              >
                Odhlásit
              </button>
            </div>
          ) : (
            <button
              onClick={onOpenLogin}
              className="bg-amber-500 hover:bg-amber-600 text-emerald-950 px-4 py-2 rounded font-semibold text-sm transition shadow"
            >
              Přihlásit přes skautIS (simulace)
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
