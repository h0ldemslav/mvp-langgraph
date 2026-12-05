import { useState, useEffect } from 'react';
import { getSkautisMockPersons, loginSkautisMock, SkautisPerson } from '../../api/auth';

export function LoginModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const [persons, setPersons] = useState<SkautisPerson[]>([]);
  const [selectedPersonId, setSelectedPersonId] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      getSkautisMockPersons()
        .then((res) => {
          setPersons(res.items);
          if (res.items.length > 0) {
            setSelectedPersonId(res.items[0].personId);
          }
        })
        .catch(() => setError('Nepodařilo se načíst seznam osob ze skautIS simulace.'));
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPersonId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await loginSkautisMock(selectedPersonId);
      localStorage.setItem('junak_token', res.token);
      window.location.reload();
    } catch {
      setError('Přihlášení selhalo.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4" role="dialog" aria-modal="true" aria-labelledby="login-title">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6 relative">
        <h2 id="login-title" className="text-xl font-bold text-gray-900 mb-4">Přihlášení přes skautIS (simulace)</h2>
        <p className="text-sm text-gray-600 mb-4">
          Tohle je jednotný simulační bod pro přihlášení do skautISu. Zvolte fiktivní osobu ze seznamu:
        </p>

        {error && <div className="mb-4 p-2 bg-red-100 text-red-700 text-sm rounded">{error}</div>}

        <form onSubmit={handleLogin}>
          <div className="mb-4">
            <label htmlFor="person-select" className="block text-sm font-medium text-gray-700 mb-1">
              Vyberte skautskou osobu:
            </label>
            <select
              id="person-select"
              value={selectedPersonId}
              onChange={(e) => setSelectedPersonId(e.target.value)}
              className="w-full border border-gray-300 rounded-md p-2 text-sm focus:ring-2 focus:ring-emerald-500"
            >
              {persons.map((p) => (
                <option key={p.personId} value={p.personId}>
                  {p.firstName} {p.lastName} ({p.unit || 'Bez jednotky'}) {p.isAdmin ? '[Admin]' : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="flex justify-end space-x-3">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-gray-300 rounded-md text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              Zrušit
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 bg-emerald-600 text-white rounded-md text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              {loading ? 'Přihlašuji...' : 'Přihlásit přes skautIS (simulace)'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
