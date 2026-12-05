import { useState } from 'react';
import { useAuth } from './AuthContext';
import { SkautisPerson } from '../../api/auth';

export const DummyAuthComponent: React.FC = () => {
  const { user, logout } = useAuth();
  const [persons] = useState<SkautisPerson[]>([]);
  const [selectedPersonId, setSelectedPersonId] = useState('');

  return (
    <div className="p-6 bg-white rounded-lg shadow border border-slate-200">
      <h3 className="font-bold text-lg text-emerald-800 mb-2">Simulace skautIS přihlášení (US-F1.1, US-F1.2)</h3>
      {user ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-700">
            Přihlášen jako: <strong className="text-emerald-900">{user.firstName} {user.lastName}</strong> ({user.email}) - Role: {user.roles.join(', ')}
          </p>
          <button
            onClick={logout}
            className="px-4 py-2 bg-red-600 text-white rounded text-sm font-medium hover:bg-red-700"
          >
            Odhlásit (US-F1.2)
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-slate-600">Vyberte osobu ze seznamu simulovaného skautISu pro přihlášení bez hesla:</p>
          <div className="flex gap-2">
            <select
              value={selectedPersonId}
              onChange={(e) => setSelectedPersonId(e.target.value)}
              className="border border-slate-300 rounded p-2 text-sm flex-1"
            >
              <option value="" disabled>-- Vyberte osobu --</option>
              {persons.map((p: SkautisPerson) => (
                <option key={p.personId} value={p.personId}>
                  {p.firstName} {p.lastName} ({p.unit || 'Bez jednotky'} {p.isAdmin ? '- Admin' : ''})
                </option>
              ))}
            </select>
            <button
              onClick={() => selectedPersonId && alert(selectedPersonId)}
              disabled={!selectedPersonId}
              className="px-4 py-2 bg-emerald-700 text-white rounded text-sm font-medium hover:bg-emerald-800 disabled:opacity-50"
            >
              Přihlásit
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
